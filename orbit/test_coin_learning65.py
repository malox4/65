import unittest
import pandas as pd
from orbit.coin_learning65 import CoinMemory,CoinPolicy
class CoinLearningTests(unittest.TestCase):
    def test_wait_no_future_then_allow(self):
        m=CoinMemory(CoinPolicy(min_closed=3,window=10,min_score=.05))
        t=pd.Timestamp('2026-11-20T00:00Z');k=('BTC',1)
        self.assertTrue(m.begin(k));self.assertFalse(m.begin(k))
        self.assertEqual(m.assess(k,t)['status'],'COIN_COLD')
        for i in range(3):
            end=t+pd.Timedelta(hours=i+1);m.close_shadow(k,2,end)
            self.assertTrue(m.begin(k))
        self.assertEqual(m.assess(k,t)['status'],'COIN_COLD')
        self.assertEqual(m.assess(k,t+pd.Timedelta(hours=4))['status'],'PASS')
        self.assertEqual(m.assess(('BTC',-1),t+pd.Timedelta(hours=4))['status'],'COIN_COLD')
    def test_losses_pause_and_revalidate(self):
        m=CoinMemory(CoinPolicy(min_closed=3,window=10,cooldown_hours=48,min_new_shadow=4))
        t=pd.Timestamp('2026-12-01T00:00Z');k=('SUN',-1)
        for j in range(3):m.close_shadow(k,2,t)
        m.close_actual(k,-1,t);m.close_actual(k,-1,t+pd.Timedelta(hours=1))
        self.assertEqual(m.assess(k,t+pd.Timedelta(hours=50))['status'],'COIN_PAUSE')
        for j in range(4):m.close_shadow(k,2,t+pd.Timedelta(hours=j+2))
        self.assertEqual(m.assess(k,t+pd.Timedelta(hours=10))['status'],'COIN_PAUSE')
        self.assertEqual(m.assess(k,t+pd.Timedelta(hours=50))['status'],'PASS')
    def test_negative_coin_rejected(self):
        m=CoinMemory();t=pd.Timestamp('2026-12-01T00:00Z');k=('XRP',1)
        for _ in range(20):m.close_shadow(k,-1,t)
        self.assertEqual(m.assess(k,t)['status'],'COIN_WEAK')
if __name__=='__main__':unittest.main()
