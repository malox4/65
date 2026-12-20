import sqlite3
import unittest
from orbit.council65 import Position
from orbit.desk65 import Policy,risk
from orbit.governance65 import governance
from orbit.entry_council65 import ALL_ROLES

class MarginTests(unittest.TestCase):
    def policy(self):
        return Policy(equity=300,risk_fraction=.01,aggregate_risk_fraction=.03,
                      max_notional_fraction=10,min_margin=20,extra_cost_rate=.0006)
    def test_minimum_and_cost(self):
        x=risk(Position.open(100,99.5,102),self.policy())
        self.assertEqual(x['minimum_notional'],400)
        self.assertGreaterEqual(x['notional'],400)
        self.assertLessEqual(x['risk_dollars'],3.0000001)
        self.assertAlmostEqual(x['estimated_cost_rate'],.0022)
    def test_never_shrink_stop_or_margin(self):
        x=risk(Position.open(100,98,106),self.policy())
        self.assertEqual(x['status'],'BLOCK')
        self.assertEqual(x['notional'],0)
    def test_portfolio_cap(self):
        p=Position.open(100,99.5,102)
        x=risk(p,self.policy(),[dict(risk_dollars=8.9,notional=400)])
        self.assertEqual(x['status'],'BLOCK')
    def test_treasury_margin_vs_notional(self):
        db=sqlite3.connect(':memory:')
        s=risk(Position.open(100,99.5,102),self.policy())
        advice=dict(recommendation='PAPER_RESEARCH_ONLY',forecast=dict(effective_n=30,score=.2))
        r=dict(asof='2026-12-01T10:00:00Z',council={'gate':'RESEARCH_PASS','evidence':{'plan':{},'learning_advice':advice}},
              risk=s,debate={'status':'PAPER_REVIEW_PASS','second':[dict(role=x,action='APPROVE') for x in ALL_ROLES],
                             'chair':{'action':'APPROVE','winner_role':'H1'}})
        result=governance(db,r,lambda _:dict(action='APPROVE',argument='fixture',counterargument='fixture',evidence_ids=['plan']))
        self.assertEqual(result['allocation'],400)
        self.assertEqual(result['margin_allocation'],20)
        self.assertEqual(result['unit'],'USD_PAPER_NOTIONAL')
        db.close()

if __name__=='__main__':unittest.main()
