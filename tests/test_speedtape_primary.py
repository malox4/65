import unittest
import numpy as np
from bot.research.speedtape_primary import PROFILE, W, active_sessions, sec, speed_state_h1, last_closed_h1

class PrimaryPaperProfileTests(unittest.TestCase):
    def test_frozen_profile_is_paper_only(self):
        self.assertEqual(PROFILE["id"],"fleet65-speedtape-h1-veto-paper-v1")
        self.assertEqual(PROFILE["execution"],"paper_only")
        self.assertEqual(PROFILE["initial_balance_usd"],300)
        self.assertEqual(PROFILE["margin_cap_usd"],20)
        self.assertEqual(PROFILE["max_positions"],2)
        self.assertFalse(PROFILE["time_exit"])
    def test_iana_sessions_dst_and_boundary(self):
        self.assertEqual(active_sessions(sec("2026-01-15T23:00:00")),[])
        self.assertEqual(active_sessions(sec("2026-01-15T00:00:00")),["Tokyo"])
        self.assertIn("London",active_sessions(sec("2026-07-15T07:30:00")))
        self.assertNotIn("London",active_sessions(sec("2026-01-15T07:30:00")))
        self.assertIn("NewYork",active_sessions(sec("2026-07-15T12:00:00")))
        self.assertNotIn("NewYork",active_sessions(sec("2026-01-15T12:00:00")))
    def test_original_speedtape_memory_has_no_future(self):
        x=np.tile([100.,101.,99.,100.,1.,100.],(28*60,1))
        x[20*60:21*60]=[100.,101.,98.,100.8,100.,10000.]
        state=speed_state_h1(x,.01)
        self.assertEqual(state[19],0)
        self.assertEqual(state[20],1)
        self.assertEqual(state[25],1)
        self.assertEqual(state[26],0)
        self.assertEqual(last_closed_h1(state,W+20*3600+3599),0)
        self.assertEqual(last_closed_h1(state,W+21*3600),1)
        self.assertEqual(last_closed_h1(state,W+26*3600),1)
        self.assertEqual(last_closed_h1(state,W+27*3600),0)
        np.testing.assert_array_equal(speed_state_h1(x[:21*60+1],.01),state[:21])
    def test_fresh_opposite_short_memory(self):
        x=np.tile([100.,101.,99.,100.,1.,100.],(22*60,1))
        x[20*60:21*60]=[100.,102.,99.,99.2,100.,10000.]
        self.assertEqual(speed_state_h1(x,.01)[20],-1)

if __name__=="__main__": unittest.main()
