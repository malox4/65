import unittest
import pandas as pd
import numpy as np
from orbit.fleet65 import simulate_batch,stats,history_paths,debate,portfolio,rank_universe,FEE,TEST,TF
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
    def test_cutoff_is_not_timeout(self):
        p=plan('FIXED')
        bars=np.array([[1,1.001,.999,1]]*8)
        for length in (1,7):
            y=simulate_batch(bars[None,:length,:],p)
            self.assertEqual(y['reason'][0],'OPEN_AT_CUTOFF')
            self.assertTrue(np.isnan(y['net'][0]))
            self.assertEqual(y['exit_i'][0],-1)
            with self.assertRaisesRegex(ValueError,'Incomplete historical paths'):stats(y)
        y=simulate_batch(bars[None,:,:],p)
        self.assertEqual(y['reason'][0],'TIME')
        self.assertAlmostEqual(y['net'][0],-FEE)
        p=plan('FIXED','PULLBACK')
        y=simulate_batch(bars[None,:2,:],p)
        self.assertEqual(y['reason'][0],'ENTRY_PENDING_AT_CUTOFF')
        self.assertTrue(np.isnan(y['net'][0]))
        y=simulate_batch(bars[None,:3,:],p)
        self.assertEqual(y['reason'][0],'NO_FILL')
        self.assertEqual(y['net'][0],0.)
        delayed=np.array([[1,1.001,.999,1],[1,1.001,.994,.995]])
        y=simulate_batch(delayed[None,:,:],p)
        self.assertTrue(y['filled'][0])
        self.assertEqual(y['reason'][0],'OPEN_AT_CUTOFF')
        self.assertTrue(np.isnan(y['net'][0]))
        self.assertEqual(y['duration'][0],1)
    def test_scheduled_defense_precedes_later_wick_both_sides(self):
        a=np.array([[1,1.001,.999,1]]*4+[[1,1,.993,.994],[.996,.998,.985,.99]])
        for side in (1,-1):
            bars=a if side==1 else 2-a[:,[0,2,1,3]]
            p=plan();p['direction']=side
            z=simulate_batch(bars[None,:,:],p)
            self.assertEqual(z['reason'][0],'PLAN_B_EXIT')
            self.assertAlmostEqual(z['net'][0],-.004-FEE)
            self.assertAlmostEqual(z['mae'][0],-.7)
            s=start(p,100,TEST)
            for i,row in enumerate(bars*100):
                d=dict(zip(('open','high','low','close'),row))
                d.update(start=(TEST+pd.Timedelta(minutes=i)).isoformat(),closed=True)
                ingest(s,d)
            self.assertEqual(s['reason'],'PLAN_B_REVERSAL')
            self.assertAlmostEqual(s['net'],z['net'][0])
        # A stop crossed already at the open still wins.
        a[-1]=[.985,.998,.98,.99]
        z=simulate_batch(a[None,:,:],plan())
        self.assertEqual(z['reason'][0],'SL')
        self.assertAlmostEqual(z['net'][0],-.015-FEE)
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
