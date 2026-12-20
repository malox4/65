import unittest
import pandas as pd
from orbit.session_stoch65 import signals,replay,as_evidence,STEP
from orbit.research_panel65 import panel

def sample(day='2026-06-01',short=False):
    start=pd.Timestamp(day+' 08:45',tz='America/New_York')
    ix=pd.date_range(start,periods=25,freq='5min')
    c=[110-i for i in range(9)]+[103,106,108]+[108]*13
    o=[x-.3 for x in c]
    b=pd.DataFrame(dict(open=o,high=[x+1 for x in c],low=[x-1 for x in c],close=c),index=ix)
    if short:
        b=200-b
        b[['high','low']]=b[['low','high']].to_numpy()
    return b

class TestSession(unittest.TestCase):
    def test_long_short_and_dst(self):
        for day in ('2026-06-01','2026-12-01'):
            for d in (1,-1):
                b=sample(day,d==-1);s=signals(b)
                self.assertEqual(len(s),1)
                self.assertEqual(s[0].direction,d)
                self.assertGreaterEqual(pd.Timestamp(s[0].signal_at).tz_convert('America/New_York').hour,9)
                self.assertEqual(pd.Timestamp(s[0].signal_at).minute%5,0)
    def test_no_future_signal(self):
        b=sample();s=signals(b)[0]
        cutoff=pd.Timestamp(s.signal_at)
        self.assertEqual(signals(b.loc[b.index<cutoff]),[s])
        self.assertEqual(signals(b.loc[b.index<cutoff-STEP]),[])
    def test_stop_before_target(self):
        b=sample(); s=signals(b)[0]; t=pd.Timestamp(s.signal_at)
        b.loc[t,['high','low']]=[180,80]
        r=replay(b,rr=2)[0];self.assertEqual(r['reason'],'SL')
        self.assertLess(r['net_R'],0)
    def test_no_fill_on_missing_next_open(self):
        b=sample(); t=pd.Timestamp(signals(b)[0].signal_at)
        self.assertEqual(replay(b.drop(t)),[])
    def test_evidence_expiration_and_panel(self):
        from orbit.signal_fusion65 import fuse
        s=signals(sample())[0]
        e=as_evidence(s,'TEST','fixture')
        t=pd.Timestamp(s.signal_at)
        m=fuse([e],'TEST',t.isoformat(),1)
        self.assertEqual(m['families']['session_stoch']['vote'],1)
        self.assertEqual(fuse([e],'TEST',(t+pd.Timedelta(minutes=16)).isoformat(),1)['families']['session_stoch']['state'],'MISSING')
        snap={'asof':t.isoformat(),'evidence':{'plan':{'entry':10,'initial_stop':9,'initial_target':20},
            'frames':{'1h':{'trend':1},'4h':{'trend':-1},'24h':None},
            'last_closed_price':10,'availability':{'news':False},'risk':{}}}
        x=panel(snap,m,{k:{'status':'MISSING'} for k in ('fundamentals','derivatives','token_unlock','microstructure')})
        self.assertEqual(x['competing_cases']['bull']['supporting_frames'],['1h'])
        self.assertIn('session_stoch',x['competing_cases']['bull']['supporting_sources'])
        self.assertEqual(x['analysts']['sentiment']['state'],'MISSING')
    def test_naive_rejected(self):
        b=sample(); b.index=b.index.tz_localize(None)
        with self.assertRaises(ValueError):signals(b)

if __name__=='__main__':unittest.main()
