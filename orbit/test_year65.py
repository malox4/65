import unittest
from orbit.year65 import transport
from orbit.entry_council65 import ALL_ROLES,model_debate
class YearTests(unittest.TestCase):
    def test_rule_transport_and_abstention(self):
        ctx=dict(direction=1,variant='structure',trigger_match=1,flow=.5,momentum=.5)
        ev=dict(plan={'entry':100},last_closed_price=100,frames={k:dict(trend=1,atr=2) for k in ('1h','4h','24h')},
            risk={'net_rr':2.},desk_risk={'status':'PASS'},simulation={'mean_net_pct':.1},availability={},
            learning_advice={'recommendation':'PAPER_RESEARCH_ONLY'})
        z=model_debate(transport(ctx),{'gate':'RESEARCH_PASS','evidence':ev},history={})
        self.assertEqual(z['status'],'PAPER_REVIEW_PASS')
        self.assertEqual(len(z['second']),21)
        self.assertEqual(next(x for x in z['second'] if x['role']=='NEWS_MONITOR')['action'],'ABSTAIN')
        self.assertIn(z['chair']['winner_role'],ALL_ROLES)
    def test_missing_data_abstains(self):
        ctx={'direction':1}
        for role in ('SCALPER','NEWS_FLOW','NEWS_MONITOR','DISCLOSURES_TRACKER'):
            # Minimal evidence sufficient for explicit missing-source abstention.
            ev={'frames':{},'risk':{},'desk_risk':{}}
            self.assertEqual(transport(ctx)({'role':role,'evidence':ev})['action'],'ABSTAIN')
if __name__=='__main__':unittest.main()
