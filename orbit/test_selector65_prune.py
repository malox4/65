import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from orbit.committee65 import RULES, direction_vote, load_strategy_profile
from orbit.selector65_prune import state, assess

class PruneTest(unittest.TestCase):
    def test_pruned_ballots_cannot_vote_and_abstentions_count(self):
        roster=RULES[:10]
        votes={k: (0 if k in roster[6:] else -1) for k in RULES}
        r=direction_vote(votes,.7,roster)
        self.assertEqual((r["decision"],r["abstain"],r["required"],r["total"]),("WAIT",4,7,10))
        self.assertEqual(len(r["excluded"]),40)
        votes[roster[6]]=-1
        self.assertEqual(direction_vote(votes,.7,roster)["decision"],"SHORT")

    def test_invalid_profile_never_falls_back_to_all(self):
        with TemporaryDirectory() as d:
            p=Path(d)/"profile.json"
            for active in [[],["invented"],[RULES[0],RULES[0]],[{}]]:
                p.write_text(json.dumps(dict(version=1,mode="PAPER_ONLY",active=active)))
                with self.assertRaises(ValueError):load_strategy_profile(p)

    def test_repeated_loss_not_same_as_low_count_or_single_exit(self):
        stats=lambda x,n=40:dict(n=n,days=7,coins=10,mean_net_r=x)
        good={"fixed":stats(.2),"atr":stats(.15)}
        loss={"fixed":stats(-.3),"atr":stats(-.15)}
        self.assertEqual(state(loss,loss),"disabled_repeated_negative")
        self.assertEqual(state(loss,good),"shadow_inconclusive")
        self.assertEqual(state(loss,{"fixed":stats(-.2,10),"atr":stats(-.11)}),"shadow_inconclusive")
        self.assertEqual(state(good,good),"active_confirmed")

    def test_december_result_cannot_change_profile(self):
        k=RULES[0]
        def result(v):
            rows=[dict(t="2026-12-01T00:00:00+00:00",symbol="BTC",segment="dec_observed",
                       votes={k:-1},references={"-1:fixed":v,"-1:atr":v})]
            return assess(rows)[0]
        self.assertEqual(result(-2)["status"],result(2)["status"])
        self.assertEqual(result(2)["status"],"disabled_silent_in_screen")

if __name__=="__main__":
    unittest.main()
