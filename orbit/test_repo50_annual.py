import unittest
import pandas as pd
from orbit.repo50_annual import summary,study
class AnnualTests(unittest.TestCase):
    def test_requires_quarter_stability(self):
        a=[(pd.Timestamp(f'2026-{m:02d}-01',tz='UTC'),1.) for m in [1,4,7,10] for _ in range(15)]
        self.assertEqual(summary(a)['status'],'PASS')
        b=[(pd.Timestamp(f'2026-{m:02d}-01',tz='UTC'),3. if m==1 else -.1) for m in [1,4,7,10] for _ in range(15)]
        self.assertEqual(summary(b)['status'],'WEAK')
    def test_no_overlapping_shadow_labels(self):
        t=pd.Timestamp('2026-01-01',tz='UTC')
        def row(i,end):
            return {'coin':'BTC','d':1,'t':t+pd.Timedelta(hours=i),'shadow_end':t+pd.Timedelta(hours=end),'regime':1,'R':1.,'votes':{'tape':1},'groups':{'reaction':1}}
        k,m=study([row(0,5),row(1,3),row(5,6)])
        self.assertEqual(m['nonoverlap_shadow_outcomes'],2)
        self.assertEqual(k['BTC:1']['n'],2)
if __name__=='__main__':unittest.main()
