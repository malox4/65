import unittest
from orbit.video30 import *
from orbit.video30_agent import advise
from orbit.video30_report import train
class TestVideo(unittest.TestCase):
 def test_future(self):
    x=aggregate(load_minute('BTC',['2026-11'],'minute'),1,15)
    a,_=features(x);b,_=features(x.iloc[:550]);self.assertEqual(len(a),30)
    for key in a:np.testing.assert_array_equal(a[key][:550],b[key])
 def test_filter(self):
    x=pd.read_csv(P/'profiles.csv.gz');self.assertEqual(len(x),3600)
    a=train(x,True);x.dec_pnl=999999;pd.testing.assert_frame_equal(a,train(x,True))
    self.assertEqual(advise('1000PEPE',15,None,'2026-12-18T00:00Z')['action'],'WAIT')
