import unittest
import sqlite3
import pandas as pd
import numpy as np
from orbit.desk65 import *
from orbit.desk65_replay import simulate
class DeskTests(unittest.TestCase):
    def test_risk_budget(self):
        p=Position.open(100,99,103);z=risk(p,Policy())
        self.assertLessEqual(z['risk_dollars'],1.5+1e-9)
        self.assertEqual(z['status'],'PASS');self.assertFalse(z['actual_liquidation_known'])
        self.assertEqual(risk(p,Policy(),[z,z,z])['status'],'BLOCK')
    def test_extra_dated(self):
        e=dict(family='token_unlock',symbol='SOL',id='a',observation={'unlock_usd':123},source_ref='https://example.org',
          observed_at='2026-12-01T00:00:00Z',available_at='2026-12-01T01:00:00Z')
        self.assertEqual(extra_evidence([e],'SOL','2026-12-01T00:30:00Z')['token_unlock']['status'],'MISSING')
        self.assertEqual(extra_evidence([e,e],'SOL','2026-12-01T01:30:00Z')['token_unlock']['status'],'AVAILABLE')
        self.assertEqual(len(extra_evidence([e,e],'SOL','2026-12-01T01:30:00Z')['token_unlock']['records']),1)
    def ticket(self,db,status='PAPER_REVIEW_PASS',symbol='BTC'):
        p=Position.open(100,99,103);pol=Policy()
        return save_ticket(db,dict(status=status,symbol=symbol,asof='2026-12-01T10:00:00+00:00',
          council={'evidence':{'plan':asdict(p)}},policy=asdict(pol),risk=risk(p,pol)))
    def test_ticket_and_postmortem(self):
        db=journal(':memory:')
        k=self.ticket(db,'RESEARCH_PASS')
        with self.assertRaises(ValueError):activate_paper(db,k)
        k=self.ticket(db);pid=activate_paper(db,k);self.assertEqual(activate_paper(db,k),pid)
        with self.assertRaises(ValueError):postmortem(db,k)
        event=dict(id=pid,source='TradingView',closed=True,start='2026-12-01T10:00:00Z',open=100,high=103.1,low=99.5,close=102)
        r=ingest(db,event,'/nonexistent');self.assertEqual(r['status'],'TP')
        z=postmortem(db,k);self.assertAlmostEqual(z['net_pct'],2.84)
        self.assertEqual(postmortem(db,k),z)
    def test_tamper(self):
        db=journal(':memory:');k=self.ticket(db)
        db.execute("UPDATE desk_tickets SET body='{}' WHERE id=?",(k,));db.commit()
        with self.assertRaises(ValueError):activate_paper(db,k)
    def test_replay_no_overlap(self):
        r=pd.DataFrame([dict(coin='BTC',t='2026-12-01T10:00:00Z',entry=100,stop=99,target=103,status='TP',end='2026-12-01T12:00:00Z',net=2.84),
                        dict(coin='BTC',t='2026-12-01T11:00:00Z',entry=100,stop=99,target=103,status='SL',end='2026-12-01T13:00:00Z',net=-1.16)])
        z=simulate(r,Policy());self.assertEqual(z['closed'],1);self.assertEqual(z['skipped'],1)
    def test_real_snapshot(self):
        t=pd.Timestamp('2026-12-01T00:00:00Z')
        ix=pd.date_range(t-pd.Timedelta(days=60),periods=1450,freq='h');c=np.linspace(90,110,len(ix))
        b=pd.DataFrame(dict(open=c,high=c+.5,low=c-.5,close=c),index=ix)
        z=review(b,'BTC',t,Position.open(110,108,116))
        self.assertEqual(z['execution'],'PAPER_ONLY');self.assertEqual(z['extra']['fundamentals']['status'],'MISSING')
        self.assertIn(z['status'],('RESEARCH_PASS','BLOCK'))
if __name__=='__main__':unittest.main()
