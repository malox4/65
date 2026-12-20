import unittest
import numpy as np
import pandas as pd
from unittest.mock import patch
from orbit.pullback65 import signals,simulate

class PullbackTests(unittest.TestCase):
    def data(self):
        ix=pd.date_range('2026-10-01',periods=80,freq='5min',tz='UTC')
        c=np.linspace(100,101,len(ix))
        return pd.DataFrame(dict(high=c+.1,low=c-.1,close=c),index=ix)
    def test_no_future_signals(self):
        b=self.data()
        f=signals(b)
        b.iloc[62:]*=2
        pd.testing.assert_frame_equal(f.iloc[:62],signals(b).iloc[:62])
    def test_next_bar_and_stop_priority(self):
        b=self.data();b.iloc[51]=[100.1,99.9,100.0];b.iloc[52]=[103,98,100]
        f=pd.DataFrame(dict(dir=0,atr=1.,confirm=1.),index=b.index);f.iloc[50,0]=1
        with patch('orbit.pullback65.signals',return_value=f):
            r=simulate(b,'fixed',.0016)
        self.assertEqual(len(r),1)
        self.assertEqual(r[0]['entry_time'],b.index[51].isoformat())
        self.assertEqual(r[0]['exit_time'],b.index[52].isoformat())
        self.assertEqual(r[0]['status'],'SL')
        self.assertAlmostEqual(r[0]['net_pct'],-1.36)
    def test_no_time_exit(self):
        b=self.data()
        f=pd.DataFrame(dict(dir=0,atr=1.,confirm=1.),index=b.index);f.iloc[50,0]=1
        with patch('orbit.pullback65.signals',return_value=f):
            r=simulate(b,'fixed',.0016)
        self.assertEqual(r[0]['status'],'OPEN')
        self.assertEqual(r[0]['bars_held'],28)
if __name__=='__main__':unittest.main()
