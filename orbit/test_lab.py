import unittest
from . import lab_test as lab
from .lab_market import *

class TestLab(unittest.TestCase):
    def test_prefix(self):
        for s in ['BTC','LINK']:
            x=load(s); b=load('BTC')
            with np.load(DIR/f'lab_{s}.npz') as z:
                rules,_=extra(x[:6016],coins.set_index('symbol').tick[s],s,b[:6016],z['delta'][:6016])
                for k,v in rules.items():
                    self.assertTrue(np.array_equal(v,z[k][:6016]),(s,k))
    def test_double_touch(self):
        old=getattr(lab,'markets',{}),getattr(lab,'atr',None)
        try:
            lab.atr=np.array([[.004]])
            a=np.tile([[100],[102],[98],[100],[500]],(1,80)).astype(float)
            a[:,15]=[120,121,119,120,1]
            lab.markets={0:(a,np.array([],int),np.array([]))}
            lab.trade.cache_clear()
            for side in [1,-1]:
                r=lab.trade(0,0,side,15,2)
                self.assertEqual(r[4],100)
                self.assertEqual(r[6],'stop')
                self.assertAlmostEqual(r[7],-60)
        finally:
            lab.markets,lab.atr=old
            lab.trade.cache_clear()
    def test_calendar(self):
        self.assertEqual(len(calendar),14)
        self.assertTrue(all(lab.near_news(15)[np.searchsorted(E,t)] for t,_ in calendar))
    def test_results(self):
        f=pd.read_csv(ROOT/'lab_hs.csv')
        self.assertEqual(len(f),214)
        self.assertAlmostEqual(f.net_bp.sum(),323.643,places=2)
        self.assertLess(f[f.range_pct<3].net_bp.sum(),0)
        self.assertLess(f.net_bp.sum()-f.net_bp.max(),0)
        self.assertEqual(len(pd.read_csv(ROOT/'lab_spot.csv').symbol.unique()),100)
