import unittest
import numpy as np
import pandas as pd
from orbit.repo50_channels import fifty,bases,agg
from orbit.repo50_replay import FAMILIES,DERIVED,groups

class Repo50Tests(unittest.TestCase):
    def test_family_coverage_no_duplicate_derived_votes(self):
        names=set(bases)|set('EMA2050 SweepBOS orbit_momentum orbit_revert orbit_breakout orbit_volatility volume_shock relative_reversal'.split())
        f=' '.join(FAMILIES.values()).split()
        self.assertEqual(len(names),50)
        self.assertEqual(len(f),len(set(f)))
        self.assertEqual(names,set(f)|DERIVED)
        self.assertEqual(sum(groups({'families_2':1,'repo_3_bars3':1}).values()),0)
    def test_aggregate_closed(self):
        ts=pd.date_range('2026-12-01T01:00Z',periods=8,freq='h')
        a=np.column_stack([ts.asi8//10**9,np.ones((8,6))])
        s=agg(a,4)
        self.assertEqual(len(s),1)
        self.assertEqual(s.step,14400)
        self.assertEqual(pd.Timestamp(s.time[0],unit='s',tz='UTC').hour,4)
    def test_fifty_channels_shape(self):
        n=600;ts=pd.date_range('2026-10-01',periods=n,freq='h',tz='UTC')
        c=100+np.sin(np.arange(n)/7);a=np.column_stack([ts.asi8//10**9,c,c+.5,c-.5,c,np.full(n,1000),c*1000])
        rules,A=fifty(a,.01,'BTC',a,np.zeros(n))
        self.assertEqual(len(rules),50)
        self.assertTrue(all(len(v)==n and np.isin(v,[-1,0,1]).all() for v in rules.values()))
if __name__=='__main__':unittest.main()
