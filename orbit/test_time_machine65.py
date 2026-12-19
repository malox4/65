import unittest
import numpy as np
import pandas as pd
from time_machine65 import replay

class ReplayTest(unittest.TestCase):
    def setUp(self):
        self.t=pd.Timestamp('2026-12-19 12:00Z')
        self.idx=pd.date_range(end=self.t-pd.Timedelta(hours=1),periods=1440,freq='h')
    def candles(self,h,l):
        return pd.DataFrame({'open':100.,'high':h,'low':l,'close':100.},index=self.idx)
    def test_both_levels_short_stop(self):
        r=replay(self.candles(104.,96.),self.t,100,103,97,n=100)
        self.assertEqual(r['sl'],1)
        self.assertAlmostEqual(r['mean_net_pct'],-3.16)
    def test_both_levels_long_stop(self):
        r=replay(self.candles(104.,96.),self.t,100,97,103,n=100)
        self.assertEqual(r['sl'],1)
    def test_tp(self):
        r=replay(self.candles(101.,96.),self.t,100,103,97,n=100)
        self.assertEqual(r['tp'],1)
        self.assertAlmostEqual(r['mean_net_pct'],2.84)
    def test_time_and_future(self):
        a=self.candles(101.,99.)
        r=replay(a,self.t,100,103,97,n=100)
        self.assertEqual(r['timeout'],1)
        a.loc[self.t]=[100,120,10,50]
        self.assertEqual(r,replay(a,self.t,100,103,97,n=100))
    def test_missing(self):
        with self.assertRaises(ValueError):
            replay(self.candles(101.,99.).iloc[-100:],self.t,100,103,97)
if __name__=='__main__': unittest.main()
