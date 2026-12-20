import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
from orbit.committee65 import RULES, EXIT_ROLES, direction_vote, scan, candidate_plans, exit_debate, run

def fixture_votes(n,d=-1):
    return {k:d if i<n else 0 for i,k in enumerate(RULES)}
def plan(k,sl=102,tp=94):
    return dict(id=k,direction=-1,entry=100,sl=sl,tp=tp,stop_atr=1.2,structure_stop_distance=0.,structure_target_distance=0.,
        risk_pct=2.16,net_rr=2.7,simulation=dict(mean_net_pct=.2,mean_R=.1,tp=.4,sl=.5))

class CommitteeTest(unittest.TestCase):
    def setUp(self):
        self.t=pd.Timestamp('2026-12-20T12:00Z')
        ix=pd.date_range(end=self.t,freq='min',periods=14401)
        self.m=pd.DataFrame({1:100.,2:101.,3:99.,4:100.,5:10.,7:1000.,10:500.},index=ix)
        hi=pd.date_range(end=self.t-pd.Timedelta(hours=1),freq='h',periods=720)
        self.h=pd.DataFrame(dict(open=100.,high=101.,low=99.,close=100.),index=hi)
    def test_majority_of_total_and_threshold(self):
        self.assertEqual(direction_vote(fixture_votes(25))['decision'],'WAIT')
        z=direction_vote(fixture_votes(26))
        self.assertEqual(z['decision'],'SHORT');self.assertEqual(z['abstain'],24)
        self.assertEqual(direction_vote(fixture_votes(41),.84)['decision'],'WAIT')
        self.assertEqual(direction_vote(fixture_votes(42),.84)['decision'],'SHORT')
        self.assertEqual(direction_vote(fixture_votes(30,1))['direction'],1)
        with self.assertRaises(ValueError):direction_vote({'a':1})
    def test_scan_closed_candles(self):
        def signals(a,*args):
            self.assertLess(a[-1,0],self.t.timestamp())
            return {k:np.full(len(a),v) for k,v in fixture_votes(30).items()},None
        with patch('orbit.committee65.fifty',signals):
            a=scan(self.m,self.m,'BTC',self.t,.01)
            self.m.loc[self.t]=np.nan
            self.assertEqual(a,scan(self.m,self.m,'BTC',self.t,.01))
            self.assertEqual(a['short'],30)
            with self.assertRaises(ValueError):scan(self.m.iloc[:-2],self.m,'BTC',self.t,.01)
    def test_candidates_use_prior_and_valid_short(self):
        def sim(b,t,e,s,tp,**kw):
            self.assertLess(b.index[-1],t)
            self.assertLess(tp,e);self.assertGreater(s,e)
            return dict(mean_net_pct=.3,mean_R=.2,tp=.4,sl=.5)
        with patch('orbit.committee65.replay',sim):
            a=candidate_plans(self.h,self.t,-1,.01)
            future=pd.concat([self.h,pd.DataFrame(dict(open=4,high=5,low=3,close=4),index=[self.t])])
            self.assertEqual(a,candidate_plans(future,self.t,-1,.01))
        self.assertTrue(a);self.assertTrue(all(x['net_rr']>=1.5 for x in a))
    def test_runoff_and_veto(self):
        a=plan('A');b=plan('B',103,90);b['simulation']['mean_net_pct']=.3
        z=exit_debate([a,b],-1)
        self.assertEqual(z['decision'],'SELECTED');self.assertEqual(len(z['first']),7);self.assertEqual(len(z['second']),7)
        calls=[]
        def model(r):
            calls.append(r)
            return dict(action='A' if 'A' in r['allowed_actions'] else r['allowed_actions'][0],argument='fixture',counterargument='fixture critique',evidence_ids=['candidates'])
        self.assertEqual(exit_debate([a,b],-1,model)['plan'],a);self.assertEqual(len(calls),14)
        def veto(r):
            v=model(r)
            if r['role']=='RISK_EXIT' and r['round']==2:v['action']='WAIT'
            return v
        self.assertEqual(exit_debate([a,b],-1,veto)['decision'],'WAIT')
        self.assertEqual(exit_debate([a,b],-1,lambda r:dict(model(r),action='invented'))['decision'],'WAIT')
    def test_pipeline_blocks_without_majority_and_forwards_selected_levels(self):
        with patch('orbit.committee65.scan',return_value=direction_vote(fixture_votes(24))),patch('orbit.committee65.candidate_plans') as make,patch('orbit.committee65.review') as upper:
            self.assertEqual(run(self.m,self.m,self.h,'BTC',self.t,.01)['status'],'WAIT');make.assert_not_called();upper.assert_not_called()
        with patch('orbit.committee65.scan',return_value=direction_vote(fixture_votes(30))),patch('orbit.committee65.candidate_plans',return_value=[plan('A')]),patch('orbit.committee65.review',return_value={'status':'RESEARCH_PASS'}) as upper:
            z=run(self.m,self.m,self.h,'BTC',self.t,.01)
            self.assertEqual(z['status'],'RESEARCH_PASS');p=upper.call_args.args[3]
            self.assertEqual((p.direction,p.stop,p.target),(-1,102,94))
            self.assertEqual(upper.call_args.kwargs['strategy_votes']['direction_committee']['short'],30)
            self.assertIsNone(upper.call_args.kwargs['mentor_inputs'])
if __name__=='__main__':unittest.main()
