import unittest
import pandas as pd
import numpy as np
from orbit.fleet65 import simulate_batch,history_paths,debate,portfolio,rank_universe,FEE,TEST,TF
from orbit.fleet_monitor65 import start,ingest
def plan(mode='ADAPTIVE',entry='MARKET'):
    return dict(id='p',tf=1,risk_frac=.01,rr=3.,mode=mode,horizon=8,wait=3,direction=1,offset=-.005 if entry=='PULLBACK' else 0.,entry_type=entry,net_rr=2.,qualified=True,quality=.01,stop_basis='ATR',
      fit=dict(mean=.01,p05=-.005),validation=dict(mean=.008,p05=-.006,median_minutes=5,fill_rate=.8))
class FleetTest(unittest.TestCase):
    def test_stop_first_and_no_same_bar_tp_for_delayed_entry(self):
        p=plan('FIXED')
        x=np.array([[[1,1.04,.98,1.0]]])
        y=simulate_batch(x,p);self.assertEqual(y['reason'][0],'SL');self.assertAlmostEqual(y['net'][0],-.01-FEE)
        x=np.array([[[1,1.04,.995,1.02],[1.02,1.021,1.01,1.015]]])
        y=simulate_batch(x,plan('FIXED','PULLBACK'));self.assertTrue(y['filled'][0]);self.assertNotEqual(y['reason'][0],'TP3')
    def test_monitor_and_replay_agree_on_protection(self):
        p=plan();a=np.array([[1,1.011,.999,1.01],[1.01,1.016,1.005,1.012],[1.012,1.026,1.01,1.024],[1.024,1.025,1.009,1.013]])
        z=simulate_batch(a[None,:,:],p)
        s=start(p,100,TEST,opinions=[dict(role='SKEPTIC',action='alternative')],alternatives=[dict(id='alternative')])
        for i,row in enumerate(a*100):
            d=dict(zip(('open','high','low','close'),row));d.update(start=(TEST+pd.Timedelta(minutes=i)).isoformat(),closed=True);s=ingest(s,d)
        self.assertEqual(s['status'],'CLOSED');self.assertAlmostEqual(s['net'],z['net'][0])
        self.assertTrue(any('SKEPTIC' in e.get('advisors',[]) for e in s['events']))
        self.assertGreaterEqual(s['stop_r'],0)
    def test_closed_bar_only_and_fixed_advice(self):
        s=start(plan('FIXED'),100,TEST)
        event=dict(start=TEST.isoformat(),closed=False,open=100,high=103,low=99.5,close=101.5)
        with self.assertRaises(ValueError):ingest(s,event)
        event['closed']=True;event['high']=102;s=ingest(s,event)
        self.assertEqual(s['stop_r'],-1)
        self.assertTrue(any(e['action']=='ADVICE_ONLY' for e in s['events']))
        with self.assertRaises(ValueError):ingest(s,event)
    def test_prior_paths_future_invariant(self):
        ix=pd.date_range(TEST-pd.Timedelta(days=30),TEST+pd.Timedelta(minutes=3),freq='min')
        x=pd.DataFrame({1:100.,2:101.,3:99.,4:100.},index=ix)
        a=history_paths(x,TEST);x.loc[TEST:]=10000
        np.testing.assert_array_equal(a,history_paths(x,TEST))
    def test_council_21_and_unavailable_sources(self):
        p=plan();s=dict(direction=1,qualified=True,frames={tf:dict(side=1) for tf in TF})
        z=debate([p],s)
        self.assertEqual(z['status'],'JUDGE_PASS');self.assertEqual(len(z['opinions']),21)
        self.assertEqual(sum(o['action']=='WAIT' for o in z['opinions']),4)
        s['qualified']=False;self.assertEqual(debate([p],s)['status'],'WAIT')
    def test_daily_universe_minimum_and_causal_budget(self):
        obs=[dict(symbol=str(i),prior_quote_volume=i+1,prior_range_pct=3,prior_return_pct=1) for i in range(20)]
        r=rank_universe(obs);self.assertEqual(len(r),20);self.assertEqual(r[0]['symbol'],'19')
        with self.assertRaises(ValueError):rank_universe(obs[:19])
        t=TEST.isoformat();end=(TEST+pd.Timedelta(hours=1)).isoformat()
        rows=[dict(t=t,symbol=str(i),quality=20-i,risk_frac=.01,tf=1,filled=True,exit_time=end,net=(-.01 if i==0 else .02)) for i in range(20)]
        p,trade=portfolio(rows);self.assertEqual(p['closed'],3);self.assertEqual(p['rejected_capacity'],17)
if __name__=='__main__':unittest.main()
