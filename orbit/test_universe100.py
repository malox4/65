import unittest
import pandas as pd
import numpy as np
from .universe100 import ROOT, fills, evaluate, assess


class Coverage(unittest.TestCase):
    def test_universe(self):
        for f in ['global100','universe100','universe_by_coin']:
            a=pd.read_csv(ROOT/(f+'.csv'))
            self.assertEqual(len(a),100)
            self.assertEqual(a['rank'].nunique(),100)

    def test_cap(self):
        trades=pd.read_csv(ROOT/'universe_trades.csv')
        active={}
        for x in trades.itertuples():
            active={s:t for s,t in active.items() if t>x.enter}
            self.assertNotIn(x.symbol,active)
            active[x.symbol]=x.exit
            self.assertLessEqual(len(active),5)
            self.assertGreater(x.exit,x.enter)
            self.assertLess(x.stress,x.R)

    def test_net(self):
        data=pd.read_csv(ROOT/'universe_by_coin.csv')
        np.testing.assert_allclose(data.nov_dec_R,data.nov_R+data.dec_R,atol=2e-5)
        self.assertEqual(data.nov_dec_n.sum(),706)
        self.assertAlmostEqual(data.nov_dec_R.sum(),180.93936,places=3)

    def test_trim(self):
        a=np.zeros((100,1,5))
        a[:10,0,2]=100
        self.assertEqual(assess(a).score.iloc[0],0)

    def test_gap_and_stop(self):
        a=np.tile([0.,100.,100.,100.,100.,1000.,1000.],(200,1))
        a[3,1:5]=[90,120,89,100]
        b=fills(a,np.ones(len(a)),'swing')
        signal=np.zeros(200)
        signal[1]=1
        n,w,result,dd,stress=evaluate([1],signal,b,96,0,200)
        self.assertEqual(n,1)
        self.assertAlmostEqual(result,-10.1/3)
        self.assertAlmostEqual(dd,-result)
        self.assertLess(stress,result)

    def test_no_carry_across_splits(self):
        a=np.tile([0.,100.,100.,100.,100.,1000.,1000.],(200,1))
        b=fills(a,np.ones(len(a)),'swing')
        self.assertEqual(evaluate([4],np.ones(len(a)),b,96,0,100)[0],0)
