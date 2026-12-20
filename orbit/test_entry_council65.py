import json
import unittest
import numpy as np
import pandas as pd
from orbit.astra65 import Astra,MODEL
from orbit.entry_council65 import snapshot,model_debate,ALL_ROLES
from orbit.council65 import Position,council
from orbit.debate_llm65 import debate

class EntryTests(unittest.TestCase):
    def snap(self):
        return {'gate':'RESEARCH_PASS','evidence':{'plan':{},'availability':{}}}
    def model(self,r):
        return dict(action='APPROVE',argument='Test opinion only',evidence_ids=['plan'],counterargument='Test rebuttal')
    def test_two_rounds(self):
        calls=[]
        def model(r):
            calls.append(r);return self.model(r)
        z=model_debate(model,self.snap())
        self.assertEqual(z['status'],'PAPER_REVIEW_PASS')
        self.assertEqual(len(calls),43)
        self.assertEqual(len(ALL_ROLES),21)
        self.assertEqual(len(calls[21]['other_opinions']),20)
    def test_veto(self):
        def model(r):
            ans=self.model(r)
            if r.get('role')=='RISK_MANAGER':ans['action']='REJECT'
            return ans
        self.assertEqual(model_debate(model,self.snap())['status'],'WAIT')
    def test_model_failure(self):
        self.assertEqual(model_debate(lambda r:None,self.snap())['status'],'WAIT')
        self.assertEqual(model_debate(self.model,{'gate':'BLOCK','blockers':['risk']})['calls'],0)
        self.assertEqual(model_debate(lambda r:dict(self.model(r),evidence_ids=['fake']),self.snap())['status'],'WAIT')
    def test_history_asof(self):
        t=pd.Timestamp('2026-12-01T00:00:00Z')
        ix=pd.date_range(t-pd.Timedelta(days=60),periods=1450,freq='h')
        c=np.linspace(90,110,len(ix))
        b=pd.DataFrame(dict(open=c,high=c+.5,low=c-.5,close=c),index=ix)
        p=Position.open(110,108,116)
        a=snapshot(b,t,p)
        b.loc[t:]*=5
        self.assertEqual(a,snapshot(b,t,p))
    def test_transport(self):
        bodies=[]
        def send(b):
            bodies.append(b)
            payload=dict(action='APPROVE',argument='fixture',evidence_ids=['plan'],counterargument='fixture')
            return dict(status='completed',model=MODEL,usage=dict(input_tokens=100,output_tokens=20),
                        output=[dict(type='message',content=[dict(type='output_text',text=json.dumps(payload))])])
        a=Astra(send=send,max_calls=1)
        self.assertEqual(a({'allowed_actions':['APPROVE']})['action'],'APPROVE')
        self.assertEqual(bodies[0]['model'],MODEL)
        self.assertTrue(bodies[0]['text']['format']['strict'])
        self.assertFalse(bodies[0]['store'])
        self.assertEqual(a.summary()['calls'],1)
        with self.assertRaises(RuntimeError):a({'allowed_actions':['APPROVE']})
    def test_expanded_exit_debate(self):
        p=Position.open(100,99,103)
        r=dict(mark=102.5,profit_r=2.5,risk_veto=False,old={},new={},votes=[],action='EXTEND_TP',reason='test')
        n=Position(100,99,103,101,104)
        calls=[]
        def model(req):
            calls.append(req);return dict(action='EXTEND_TP',argument='Test only')
        z,report=debate(model,p,n,r,expanded=True)
        self.assertEqual(z,n)
        self.assertEqual(len(calls),43)
        def veto(req):
            return dict(action='HOLD' if req.get('role')=='RISK_MANAGER' else 'EXTEND_TP',argument='Test only')
        self.assertEqual(debate(veto,p,n,r,expanded=True)[0],p)

if __name__=='__main__':unittest.main()
