import unittest
from .fast import replay,np,pd
class Exits(unittest.TestCase):
 def sample(self,side=1):
  self.bars=np.full((4,60),100.)
  return ('TEST',16,side,100,100-side,1,True,[],self.bars,np.array([]),np.array([]),15)
 def test_late(self):
  for d in (1,-1):
   for k in (15,29,58,59):
    row=self.sample(d)
    self.bars[1 if d>0 else 2,k]=100+2*d
    self.assertAlmostEqual(replay(row,8)['zone_2'],200-6*(2+.02*d))
 def test_conflict_and_gap(self):
  row=self.sample()
  self.bars[:,18]=[98,105,97,104]
  self.assertAlmostEqual(replay(row,8)['zone_2'],-200-6*1.98)
 def test_move_stop_next_minute(self):
  row=self.sample()
  self.bars[:,5]=[100,101,99.5,100.8]
  self.bars[:,6]=[100.8,101,99.8,100]
  self.bars[:,7]=[100,104,100,104]
  r=replay(row,8)
  self.assertAlmostEqual(r['atr1_be'],-12)
  self.assertGreater(r['atr1_3'],280)
 def test_shared_trades(self):
  from .flow import ROOT
  old=pd.concat([pd.read_csv(ROOT/'sweep_audit.csv'),pd.read_csv(ROOT/'sweep_dec.csv')])
  df=pd.read_csv(ROOT/'fast_trades.csv')
  z=df.merge(old,on=['symbol','entry'])
  self.assertEqual(len(z),137)
  np.testing.assert_allclose(z.zone_2,z.net_bp,atol=.00001)
  self.assertTrue((df.confirmed<df.entry).all())
if __name__=='__main__':unittest.main()
