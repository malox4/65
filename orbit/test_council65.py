import json
import tempfile
import unittest
import numpy as np
import pandas as pd
from orbit.council65 import Position,council,features,track,hit
from orbit.live_council65 import db_open,open_position,ingest

class Tests(unittest.TestCase):
    def row(self, direction=1):
        r=dict(close=102,fast=101 if direction==1 else 99,slow=100,atr=.4,
               prior_high=101,prior_low=98,momentum=.01*direction)
        return pd.concat({k:pd.Series(r) for k in ('1h','4h','24h')})
    def test_extend_entry_and_protection(self):
        p=Position.open(100,99,103)
        n,r=council(p,self.row(),102.3)
        self.assertEqual(r['action'],'EXTEND_TP')
        self.assertEqual(n.target,104)
        self.assertEqual(n.entry,100)
        self.assertGreaterEqual(n.stop,100)
        self.assertEqual(len(r['votes']),10)
        self.assertTrue(any(v['counterarguments'] for v in r['votes']) or r['opposition']==0)
    def test_opposition_and_risk(self):
        p=Position.open(100,99,103)
        n,r=council(p,self.row(-1),100.6)
        self.assertIn(r['action'],('DEFEND','TIGHTEN_SL'))
        self.assertGreaterEqual(n.stop,p.stop)
        self.assertEqual(n.entry,p.entry)
    def test_short_never_widen(self):
        p=Position.open(100,101,97)
        n,r=council(p,self.row(-1),97.5)
        self.assertLessEqual(n.stop,p.stop)
        self.assertEqual(n.entry,p.entry)
    def test_no_timeout(self):
        ix=pd.date_range('2026-01-01',periods=40,freq='h',tz='UTC')
        b=pd.DataFrame(dict(open=100.,high=100.1,low=99.9,close=100.),index=ix)
        r=track(b,features(b),ix[0],Position.open(100,99,103))
        self.assertEqual(r['status'],'OPEN')
        self.assertEqual(r['hours'],40)
        self.assertIsNone(r['exit_price'])
        self.assertEqual(track(b,features(b),ix[0],Position.open(100,99,103),'fixed_12h')['status'],'TIME')
    def test_no_future(self):
        ix=pd.date_range('2026-01-01',periods=1000,freq='h',tz='UTC')
        c=np.linspace(100,110,len(ix))
        b=pd.DataFrame(dict(open=c,high=c+.1,low=c-.1,close=c),index=ix)
        t=ix[700]
        f1=features(b).loc[t]
        b.loc[t:]*=5
        f2=features(b).loc[t]
        pd.testing.assert_series_equal(f1,f2)
    def test_old_orders_first(self):
        p=Position.open(100,99,103)
        self.assertEqual(hit(p,98,104,97),('SL',98))
    def test_model_rounds_and_veto(self):
        from orbit.debate_llm65 import debate
        p=Position.open(100,99,103)
        n,r=council(p,self.row(),102.3)
        calls=[]
        def model(req):
            calls.append(req)
            return {'action':'EXTEND_TP','argument':'Use supplied evidence only'}
        applied,z=debate(model,p,n,r)
        self.assertEqual(applied,n)
        self.assertEqual(len(calls),21)
        self.assertEqual(len(calls[10]['other_opinions']),9)
        applied,z=debate(lambda req:{'action':'HOLD','argument':'Dissent'},p,n,r)
        self.assertEqual(applied,p)
        applied,z=debate(lambda req:None,p,n,r)
        self.assertEqual(applied,p)
        self.assertEqual(z['model_status'],'unavailable')
    def test_persistent_minute(self):
        with tempfile.TemporaryDirectory() as root:
            db=db_open(root+'/test.db')
            k=open_position(db,'BTC','2026-01-01T00:00:00Z',100,99,103)
            e=dict(id=k,start='2026-01-01T00:00:00Z',closed=True,source='TradingView',open=100,high=100.1,low=99.9,close=100)
            r=ingest(db,e,root)
            self.assertEqual(r['status'],'OPEN')
            self.assertEqual(len(r['votes']),10)
            self.assertEqual(ingest(db,e,root)['action'],'DUPLICATE')
            with self.assertRaises(ValueError):ingest(db,dict(e,start='2026-01-01T00:02:00Z'),root)
            db.close();db=db_open(root+'/test.db')
            r=ingest(db,dict(e,start='2026-01-01T00:01:00Z',high=104),root)
            self.assertEqual(r['status'],'TP')
            self.assertEqual(db.execute('SELECT count(*) FROM debates').fetchone()[0],2)

if __name__=='__main__':unittest.main()
