import unittest
import numpy as np
import pandas as pd
from orbit.scenario65 import simulate, paths_from_history, analyze_scenarios
from orbit.time_machine65 import replay

class Scenarios(unittest.TestCase):
    def test_ambiguous_stop(self):
        x=np.array([[[100,104,98,101]]],float)
        r=simulate(x,100,99,103,'half_1r',0)
        self.assertEqual(r['reason'][0],'STOP')
        self.assertAlmostEqual(r['net'][0],-.01)
        self.assertFalse(r['partial'][0])
    def test_gap(self):
        x=np.array([[[96,100,95,98]]],float)
        self.assertAlmostEqual(simulate(x,100,99,103,fee=0)['net'][0],-.04)
        x=np.array([[[104,105,100,102]]],float)
        self.assertAlmostEqual(simulate(x,100,101,97,fee=0)['net'][0],-.04)
    def test_partial_and_next_bar(self):
        x=np.array([[[100,102,99.5,101.5],[101.5,102,99.9,100]]],float)
        self.assertAlmostEqual(simulate(x,100,99,103,'half_1r',0)['net'][0],.005)
        self.assertAlmostEqual(simulate(x,100,99,103,'breakeven_1r',0)['net'][0],0)
        self.assertAlmostEqual(simulate(x,100,99,103,'trail_1r',0)['net'][0],.005)
    def test_partial_target_same_bar(self):
        x=np.array([[[100,104,99.5,103]]],float)
        self.assertAlmostEqual(simulate(x,100,99,103,'half_1r',0)['net'][0],.02)
    def test_time(self):
        x=np.tile([100,100.5,99.5,100.1],(1,12,1))
        self.assertEqual(simulate(x,100,99,103,'time_6h')['hour'][0],6)
    def test_no_future_and_original(self):
        ix=pd.date_range('2026-01-01',periods=1500,freq='h',tz='UTC')
        c=100*np.exp(np.cumsum(np.random.default_rng(2).normal(0,.003,len(ix))))
        o=np.r_[c[0],c[:-1]]
        b=pd.DataFrame(dict(open=o,high=np.maximum(c,o)*1.001,low=np.minimum(c,o)*.999,close=c),index=ix)
        t=ix[-12]
        a,meta=paths_from_history(b,t,100,n=500)
        b.loc[t:]*=3
        a2,_=paths_from_history(b,t,100,n=500)
        np.testing.assert_array_equal(a,a2)
        x=analyze_scenarios(b,t,100,99,103,n=500)
        old=replay(b,t,100,99,103,n=500)
        self.assertAlmostEqual(x['exit_plans']['fixed']['mean_net_pct'],old['mean_net_pct'])
        for r in x['exit_plans'].values():
            self.assertAlmostEqual(r['tp']+r['stop']+r['timeout'],1)
            self.assertLessEqual(r['cvar05_pct'],r['p05_pct'])
        self.assertEqual(len(x['price_fan']),12)

if __name__=='__main__': unittest.main()
