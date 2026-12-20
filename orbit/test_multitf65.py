import unittest
from pathlib import Path
import numpy as np
import pandas as pd
from orbit.multitf65 import aggregate,closed_values,metrics,getlib,buildlib,utc
from orbit.repo50_individual import stats
class MultiTimeframeTests(unittest.TestCase):
 def test_aggregate_complete_only(self):
    idx=pd.date_range('2026-08-01',periods=13,freq='min',tz='UTC')
    x=pd.DataFrame({k:np.arange(13,dtype=float)+1 for k in [1,2,3,4,5,7,10]},index=idx)
    y=aggregate(x,1,5)
    self.assertEqual(len(y),2);self.assertEqual(y.iloc[0][1],1);self.assertEqual(y.iloc[0][2],5);self.assertEqual(y.iloc[0][4],5);self.assertEqual(y.iloc[0][7],15)
    z=aggregate(x.drop(idx[2]),1,5);self.assertEqual(len(z),1);self.assertEqual(z.index[0],idx[5])
 def test_reject_fake_minutes(self):
    with self.assertRaises(ValueError):aggregate(pd.DataFrame(),60,5)
 def test_no_higher_frame_lookahead(self):
    t=pd.date_range('2026-08-01',periods=3,freq='5min',tz='UTC')
    e=pd.DatetimeIndex([t[0],t[0]+pd.Timedelta(minutes=4),t[1],t[1]+pd.Timedelta(minutes=4),t[2]])
    self.assertEqual(closed_values(e,t,np.array([1,-1,1]),5).tolist(),[0,0,1,1,-1])
 def test_metrics_matches_reference(self):
    if not Path("/tmp/multitf_metrics.so").exists() or not Path("/tmp/repo50_individual_kernel.so").exists():buildlib()
    lib,_=getlib();ids=np.array([1,2,4],np.int32);end=np.array([-1,3,4,-1,7,-1,-1],np.int32);r=np.array([np.nan,1.,1.,np.nan,2.,np.nan,np.nan]);sl=np.ones(7)
    a=stats(ids,end,r,sl,1,5);b=metrics(lib,ids,end,r,sl,1,5)
    for k in ['n','wins','mean_R','score','sum_R','open']:self.assertAlmostEqual(a[k],b[k])
if __name__=='__main__':unittest.main()
