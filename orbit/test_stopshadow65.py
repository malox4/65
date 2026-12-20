import unittest
from types import SimpleNamespace
import pandas as pd
import numpy as np
from orbit.stopshadow65 import paired_path,reclaim_candidates,TEST
class StopShadowTests(unittest.TestCase):
    def test_later_tp_after_stop(self):
        ix=pd.date_range(TEST,periods=3,freq='min')
        a=np.array([[100,100.2,98.5,99],[99,101,98,100],[100,104,99,103]],float)
        r=SimpleNamespace(t=ix[0],entry=100,stop=99,target=103,side=1,coin='X',tf=5,strategy='x',mix='solo',validated=False)
        z=paired_path(r,ix,a)
        self.assertEqual(z['base_exit'],'SL');self.assertTrue(z['after_stop']);self.assertAlmostEqual(z['mae_pct'],2)
    def test_ambiguous_minute_not_later_recovery(self):
        ix=pd.date_range(TEST,periods=2,freq='min');a=np.array([[100,104,98,100],[100,101,99,100]],float)
        r=SimpleNamespace(t=ix[0],entry=100,stop=99,target=103,side=1,coin='X',tf=5,strategy='x',mix='solo',validated=False)
        z=paired_path(r,ix,a)
        self.assertEqual(z['base_exit'],'SL');self.assertTrue(z['same_minute']);self.assertFalse(z['after_stop'])
    def test_reclaim_enters_after_closed_5m(self):
        ix=pd.date_range(TEST,periods=15,freq='min');a=np.tile([100.,100.1,99.6,100.],(15,1));a[1]=[100,100.1,99.2,99.3];a[4]=[99.4,100,99.3,99.8];a[5]=[99.8,100.1,99.6,100]
        r=pd.DataFrame([dict(t=ix[0],entry=100,stop=99.4,target=102.8,side=1,coin='X',tf=5,strategy='x',mix='solo',validated=False,quality=.1,regime=0)])
        z=reclaim_candidates(r,ix,{'X':a})
        self.assertEqual(z.iloc[0].t,ix[5]);self.assertLess(z.iloc[0].stop,99.2)
if __name__=='__main__':unittest.main()
