import unittest, sqlite3
from unittest.mock import patch
import pandas as pd
import numpy as np
from orbit.mentor_council65 import MENTOR_ROLES, build_panel, replay, P, closed_triggers
from orbit.entry_council65 import ALL_ROLES,model_debate
from orbit.governance65 import governance,record_feedback,trust
class MentorCouncilTests(unittest.TestCase):
    def setUp(self):
        self.t=pd.Timestamp('2026-12-10T12:00Z')
        self.rule='zvezdin_retest'
        self.trigger=(15,self.rule,1)
        self.memory=pd.DataFrame([dict(coin='BTC',tf=15,rule=self.rule,side=1,mode='mix',fit_n=30,fit_pnl=10,val_n=10,val_pnl=5,nov_n=10,nov_pnl=5)])
        self.events=pd.DataFrame([dict(coin='BTC',tf=15,strategy=self.rule,side=1,mix='mix',t=self.t-pd.Timedelta(hours=2*i+2),end=self.t-pd.Timedelta(hours=2*i+1),net=1.,quality=.1) for i in range(10)])
    def panel(self,d=1):
        return build_panel('BTC',self.t,d,[self.trigger],self.events,self.memory)
    def snap(self,d=1):
        return dict(gate='RESEARCH_PASS',evidence=dict(plan={},mentor_evidence=self.panel(d),
            learning_advice=dict(recommendation='PAPER_RESEARCH_ONLY',forecast=dict(effective_n=30,score=.2))))
    def model(self,r):
        action='APPROVE' if 'APPROVE' in r['allowed_actions'] else 'REJECT' if 'REJECT' in r['allowed_actions'] else 'ABSTAIN'
        ans=dict(action=action,argument='fixture',counterargument='fixture rebuttal',
                 evidence_ids=['mentor_evidence'] if r.get('role') in MENTOR_ROLES else ['plan'])
        if 'role_choices' in r:ans['winner_role']='H1' if 'H1' in r['role_choices'] else 'NONE'
        return ans
    def test_27_roles_two_rounds_and_core_quorum(self):
        calls=[]
        def model(r):calls.append(r);return self.model(r)
        d=model_debate(model,self.snap(),history={})
        self.assertEqual(d['status'],'PAPER_REVIEW_PASS')
        self.assertEqual(len(calls),55)
        self.assertEqual({r['role'] for r in d['second']},set(ALL_ROLES+MENTOR_ROLES))
        self.assertEqual(d['support'],21)
        self.assertEqual(len([x for x in calls if x.get('round')==2 and len(x['other_opinions'])==26]),27)
        def core_no(r):
            a=self.model(r)
            if r.get('role') in ALL_ROLES:a['action']='ABSTAIN'
            return a
        self.assertEqual(model_debate(core_no,self.snap())['status'],'WAIT')
    def test_mentors_cannot_invent_evidence_or_override_risk(self):
        def fabricate(r):
            a=self.model(r)
            if r.get('role')==MENTOR_ROLES[1]:a['action']='APPROVE'
            return a
        self.assertEqual(model_debate(fabricate,self.snap())['status'],'WAIT')
        self.assertEqual(model_debate(self.model,self.snap(-1))['status'],'WAIT')
        def veto(r):
            a=self.model(r)
            if r.get('role')=='RISK':a['action']='REJECT'
            return a
        self.assertEqual(model_debate(veto,self.snap())['status'],'WAIT')
    def test_future_and_duplicate_shadow_not_learned(self):
        self.events=pd.concat([self.events,self.events.iloc[[0]],self.events.iloc[[0]].assign(t=self.t-pd.Timedelta(minutes=1),end=self.t+pd.Timedelta(hours=1),net=10000)])
        r=self.panel()['roles'][MENTOR_ROLES[0]]['signals'][0]
        self.assertEqual(r['shadow_closed'],10);self.assertEqual(r['shadow_pnl'],10)
        self.memory.loc[0,'nov_pnl']=-1
        self.assertEqual(self.panel()['roles'][MENTOR_ROLES[0]]['action'],'ABSTAIN')
    def test_governance_and_role_feedback(self):
        s=self.snap();d=model_debate(self.model,s,history={})
        report=dict(asof=self.t.isoformat(),council=s,debate=d,risk={'notional':100})
        db=sqlite3.connect(':memory:');g=governance(db,report,self.model)
        self.assertEqual(g['state'],'PAPER_APPROVED')
        report['governance']=g
        end=(self.t+pd.Timedelta(hours=1)).isoformat()
        for _ in range(2):record_feedback(db,'fixture',report,dict(net_R=-1,net_pct=-1),end)
        self.assertEqual(trust(db,self.t.isoformat()),{})
        self.assertEqual(trust(db,end)[MENTOR_ROLES[0]]['n'],1)
        report['debate']['second'].pop()
        self.assertEqual(governance(db,report,self.model)['state'],'WAIT')
    def test_archive_replay(self):
        r=replay(pd.read_csv(P/'events.csv.gz'),pd.read_csv(P/'learned_memory.csv.gz'))
        self.assertEqual(len(r),6)
        self.assertTrue(all(x['decision']=='WAIT' for x in r))
    def test_closed_minutes_and_family_confirmation(self):
        ix=pd.date_range(self.t-pd.Timedelta(minutes=14400),periods=14401,freq='min')
        z=pd.DataFrame({1:100.,2:101.,3:99.,4:100.,5:10.,7:1000.,10:500.},index=ix)
        def rule(x,frames,tf):
            a=np.zeros(len(x),dtype=int);a[-1]=1
            return {self.rule:a},None
        def old(a,*args):
            return {k:np.ones(len(a)) for k in ('trend_pullback','order_block')},None
        with patch('orbit.mentor6.rules',rule),patch('orbit.repo50_channels.fifty',old):
            a=closed_triggers(z,self.t,btc_minutes=z,symbol='BTC',tick=.01)
            z.loc[self.t]=np.nan
            self.assertEqual(a,closed_triggers(z,self.t,btc_minutes=z,symbol='BTC',tick=.01))
            self.assertIn(self.trigger,a)
            with self.assertRaises(ValueError):closed_triggers(z.iloc[:-2],self.t,btc_minutes=z,symbol='BTC',tick=.01)
if __name__=='__main__':unittest.main()
