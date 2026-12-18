import unittest
from .intraday import *


class IntradayTest(unittest.TestCase):
    def test_late_entry(self):
        prices=np.tile([100,100,100,100],(96,1))
        start=stamp(11)-OFFSET
        market={'BTC':(start,prices,None,None)}
        row=(0,start+93*900,-1,'BTC',1,.01)
        trade=fill(row,8,market)
        self.assertEqual(trade[1],start+95*900)
        self.assertEqual(trade[4],'day')

    def test_ledger(self):
        t=pd.read_csv(ROOT/'intraday_trades.csv',parse_dates=['entry','exit'])
        slots={}
        for x in t.itertuples():
            self.assertEqual(x.entry.date(),x.exit.date())
            self.assertLessEqual(x.exit.hour*60+x.exit.minute,1425)
            self.assertTrue(0<(x.exit-x.entry).total_seconds()<=8*3600)
            slots={s:e for s,e in slots.items() if e>x.entry}
            self.assertNotIn(x.symbol,slots)
            slots[x.symbol]=x.exit
            self.assertLessEqual(len(slots),5)
        days=pd.read_csv(ROOT/'intraday_days.csv')
        self.assertEqual(days.trades.sum(),len(t))
        self.assertAlmostEqual(days.net_R.sum(),t.R.sum(),places=4)
