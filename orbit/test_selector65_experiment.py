import unittest
import pandas as pd

from orbit.selector65 import dt
from orbit.selector65_experiment import count_votes, quorum, zone_pick, zone_outcome, macro_near
from orbit.selector65_context import known_context

class ExperimentTest(unittest.TestCase):
    def test_strategy_cannot_vote_more_than_once(self):
        votes={f"legacy:{i}":-1 if i<34 else 0 for i in range(50)}
        frame={"votes":votes}
        snap={"frames":{1:frame,5:frame,60:frame}}
        self.assertEqual(count_votes(snap),dict(long=0,short=34,abstain=16))
        self.assertFalse(quorum(count_votes(snap),-1,"strict"))
        self.assertTrue(quorum(count_votes(snap),-1,"active"))
        snap["frames"][60]={"votes":{**votes,"legacy:0":1,"legacy:34":-1,"legacy:35":-1}}
        self.assertEqual(count_votes(snap),dict(long=0,short=35,abstain=15))
        self.assertTrue(quorum(count_votes(snap),-1,"strict"))

    def test_14_of_20_is_not_35_of_50(self):
        d=dict(long=14,short=6,abstain=30)
        self.assertTrue(quorum(d,1,"active"))
        self.assertFalse(quorum(d,1,"strict"))

    def test_zone_retains_coherent_plan_and_rejects_outlier(self):
        p=dict(id="a",qualified=True,direction=-1,risk_frac=.01,rr=2.5,offset=.001,
               tf=5,entry_type="PULLBACK",stop_basis="STRUCTURE",quality=.02)
        q=dict(p,id="b",offset=.002,tf=15,stop_basis="ATR",quality=.04)
        far=dict(q,id="far",offset=.03,tf=60,quality=.10)
        self.assertEqual(zone_pick([p,q,far])["plan"],q)
        self.assertEqual(zone_pick([p,q,far],structural=True)["plan"],p)
        self.assertIsNone(zone_pick([p,dict(q,tf=5),far]))

    def test_zone_plan_uses_fleet_execution_fields(self):
        index=pd.date_range("2026-12-01",periods=31,freq="min",tz="UTC")
        df=pd.DataFrame({1:100.,2:100.2,3:99.8,4:100.},index=index)
        plan=dict(id="z",mode="FIXED",entry_type="MARKET",tf=1,offset=0,
                  risk_frac=.01,rr=2.5,direction=1,wait=1,horizon=10,quality=.01,
                  validation=dict(median_minutes=10))
        snap=dict(aligned_frames=3,aligned_libraries=2,qualified=True)
        result=zone_outcome(df,index[1],plan,snap,"BTC",index[-1])
        self.assertEqual(result["outcome"]["judge"],"JUDGE_PASS")
        self.assertEqual(result["outcome"]["reason"],"TIME")
        self.assertAlmostEqual(result["net"],-.0022)

    def test_macro_calendar_as_known(self):
        t=dt("2026-12-19T12:00:00Z")
        event=dict(event_utc="2026-12-19T12:30:00Z",confirmed_scheduled=True,
                   scope="market",source_id="calendar")
        self.assertFalse(macro_near(t,[event]))
        self.assertFalse(macro_near(t,[dict(event,known_by_utc="2026-12-19T12:20:00Z")]))
        self.assertTrue(macro_near(t,[dict(event,known_by_utc="2026-12-19T11:00:00Z")]))
        self.assertFalse(macro_near(t,[dict(event,known_by_utc="invalid")]))
    def test_future_post_abstains_and_map_is_not_direction(self):
        rows=[dict(kind="whale_flow",symbol="BTC",side=-1,source_id="fixture",
                   event_utc="2026-12-19T12:00:00Z",known_by_utc="2026-12-19T12:05:00Z"),
              dict(kind="liquidation_map",symbol="BTC",levels=[100,102],source_id="fixture",
                   event_utc="2026-12-19T12:00:00Z",known_by_utc="2026-12-19T12:00:00Z")]
        x=known_context(rows,symbol="BTC",decision=dt("2026-12-19T12:03:00Z"),direction=-1,planned_target=100.5)
        self.assertEqual(x["whale_flow"]["status"],"ABSTAIN")
        self.assertEqual(x["liquidation_map"]["nearest_level_to_target"],100)
        self.assertNotIn("agrees_with_plan",x["liquidation_map"])
        y=known_context(rows,symbol="BTC",decision=dt("2026-12-19T12:06:00Z"),direction=-1)
        self.assertTrue(y["whale_flow"]["agrees_with_plan"])

if __name__=="__main__":
    unittest.main()

