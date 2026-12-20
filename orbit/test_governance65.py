import unittest,sqlite3
from orbit.governance65 import *
from orbit.entry_council65 import ALL_ROLES,model_debate
class GovernanceTests(unittest.TestCase):
    def setUp(self):self.db=sqlite3.connect(':memory:');schema(self.db)
    def advice(self):return dict(recommendation='PAPER_RESEARCH_ONLY',forecast=dict(effective_n=30,score=.2))
    def stats(self,n,rate=.65):
        return {r:dict(approved=n,approval_win_shrunk=rate,sum_approved_R=10,influence=1) for r in ('JUDGE','SUPERBRAIN')}
    def test_tiers(self):
        self.assertEqual(tier({},self.advice(),100),10)
        self.assertEqual(tier(self.stats(20),self.advice(),100),20)
        self.assertEqual(tier(self.stats(35),self.advice(),100),30)
        self.assertEqual(tier(self.stats(35),self.advice(),22),20)
        self.assertEqual(tier({},self.advice(),9),0)
        self.assertEqual(tier({},dict(recommendation='WAIT'),100),0)
    def sample(self):
        second=[dict(role=r,action='APPROVE',argument='fixture',evidence_ids=['plan']) for r in ALL_ROLES]
        return dict(asof='2026-12-01T10:00:00Z',council={'gate':'RESEARCH_PASS','evidence':{'plan':{},'learning_advice':self.advice()}},
           risk={'notional':100},debate={'status':'PAPER_REVIEW_PASS','second':second,'chair':{'action':'APPROVE','winner_role':'H1'}})
    def model(self,r):return dict(action='APPROVE',argument='fixture',counterargument='fixture',evidence_ids=['plan'])
    def test_treasury_and_feedback(self):
        r=self.sample();g=governance(self.db,r,self.model)
        self.assertEqual(g['allocation'],10);self.assertEqual(g['winning_argument']['role'],'H1');r['governance']=g
        for i in range(2):record_feedback(self.db,'k',r,dict(net_R=-1,net_pct=-1),'2026-12-01T11:00:00Z')
        self.assertEqual(trust(self.db,'2026-12-01T10:30:00Z'),{})
        s=trust(self.db,'2026-12-01T12:00:00Z')
        self.assertEqual(len(s),24);self.assertEqual(s['JUDGE']['n'],1);self.assertEqual(s['SUPERBRAIN']['correct'],0)
    def test_veto(self):
        r=self.sample();r['debate']['risk_veto']=True
        self.assertEqual(governance(self.db,r,self.model)['allocation'],0)
        r=self.sample();r['debate']['chair']['winner_role']='INVALID'
        self.assertEqual(governance(self.db,r,self.model)['allocation'],0)
        r=self.sample();self.assertEqual(governance(self.db,r,lambda _:dict(action='REJECT',argument='risk',counterargument='risk',evidence_ids=['risk']))['state'],'WAIT')
    def test_penalty_after_sample(self):
        for i in range(16):
            self.db.execute('INSERT INTO governance_feedback VALUES(?,?,?,?,?,?,?)',(str(i),'H1','2026-12-01T10:00:00Z','2026-12-01T11:00:00Z','APPROVE',0,-1))
        self.db.commit()
        self.assertEqual(trust(self.db,'2026-12-01T12:00:00Z')['H1']['influence'],.5)
    def test_judge_selects_role(self):
        def fixture(r):
            ans=self.model(r)
            if 'role_choices' in r:ans['winner_role']='H1'
            return ans
        z=model_debate(fixture,dict(gate='RESEARCH_PASS',evidence={'plan':{}}),history={})
        self.assertEqual(z['chair']['winner_role'],'H1')
        self.assertEqual(model_debate(self.model,dict(gate='RESEARCH_PASS',evidence={'plan':{}}),history={})['status'],'WAIT')
if __name__=='__main__':unittest.main()
