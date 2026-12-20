"""Causal selection and one-slot replay tests."""
from datetime import datetime as Date, timedelta as Delta, timezone
import unittest
from orbit.selector65 import RULES, replay

T = Date(2026, 12, 1, tzinfo=timezone.utc)

def row(symbol, minute, release, net, filled=True, p=.5, rr=2.5):
    stamps = dict(t=(T+Delta(minutes=minute)).isoformat(), symbol=symbol, net=net)
    v = dict(n=10, win=p, target_rate=p, mean=.002, p05=-.008,
             median_minutes=30, fill_rate=.75)
    return dict(t=T+Delta(minutes=minute), release=T+Delta(minutes=release),
                symbol=symbol, id='test', net=net, filled=filled, risk=.01,
                frames=3, libraries=2, outcome=stamps,
                plan=dict(fit=v, validation=v, risk_frac=.0078, rr=rr, net_rr=1.5,
                          quality=.005))

class Replay(unittest.TestCase):
    def test_shadow_does_not_credit_wallet(self):
        rows=[row('A',0,5,-.01),row('B',0,4,.08)]
        r,trades,log=replay(rows,'first',T+Delta(hours=1))
        self.assertEqual(r['closed'],1)
        self.assertEqual(r['end_wallet'],298.5)
        self.assertEqual(r['comparable_picks'],1)
        self.assertEqual(r['mean_r_vs_shadow_median'],-9)
        self.assertEqual(trades[0]['symbol'],'A')
        self.assertEqual([x['selection'] for x in log],['SELECTED','SHADOW'])

    def test_reserve_even_when_no_fill_then_release_at_expiry(self):
        rows=[row('A',0,5,0,False),row('B',4,9,.01),row('C',5,8,.01)]
        r,trades,log=replay(rows,'first',T+Delta(hours=1))
        self.assertEqual(r['no_fill'],1)
        self.assertEqual(r['busy_windows'],1)
        self.assertEqual(trades[0]['symbol'],'C')
        self.assertEqual(log[1]['state'],'SLOT_BUSY')

    def test_future_outcome_does_not_change_selection(self):
        for rule in RULES:
            def selections(a,b):
                rows=[row('A',0,5,a,p=.55),row('B',0,4,b,p=.6)]
                return [x['symbol'] for x in replay(rows,rule,T+Delta(hours=1))[2] if x['selection']=='SELECTED']
            with self.subTest(rule=rule):
                self.assertEqual(selections(-.01,.08),selections(.08,-.01))

    def test_trade_at_cutoff_unsettled_does_not_inflate_balance(self):
        r,trades,log=replay([row('A',0,5,.08)],'first',T+Delta(minutes=4))
        self.assertEqual(r['open_at_cutoff'],1)
        self.assertEqual(r['end_wallet'],300)
        self.assertEqual(trades,[])
        self.assertIsNone(log[0]['outcome'])

    def test_high_win_and_high_target_choose_different_plans(self):
        rows=[row('A',0,5,.01,p=.65,rr=2.5),row('B',0,4,-.01,p=.4,rr=3)]
        for rule,sym in [('validation_win','A'),('smallest_target','A'),('largest_target','B')]:
            self.assertEqual(replay(rows,rule,T+Delta(hours=1))[1][0]['symbol'],sym)

    def test_wait_allowed(self):
        r,trades,log=replay([row('A',0,5,.08)],'positive_shadow_r',T+Delta(hours=1))
        self.assertEqual(r['wait_windows'],1)
        self.assertFalse(trades)

    def test_symbol_track_record_can_only_use_settled_shadow(self):
        rows=[row('A',0,4,.01),row('B',0,9,.01),row('C',0,8,.01),
              row('B',4,7,.01),row('C',4,7,.01)]
        r,trades,log=replay(rows,'symbol_track_record',T+Delta(hours=1))
        self.assertEqual([x['symbol'] for x in trades],['A','B'])
        self.assertEqual([x['score'] for x in log if Date.fromisoformat(x['t'])==T+Delta(minutes=4)],[0,0])

if __name__ == '__main__':
    unittest.main()
