import unittest
from orbit.signal_fusion65 import fuse
class FusionTests(unittest.TestCase):
    def event(self,f='news',id='1',direction=1,**kwargs):
        return dict(family=f,id=id,direction=direction,symbol='BTC',source_ref='https://example.org/event',
          observed_at='2026-12-19T19:00:00Z',available_at='2026-12-19T19:01:00Z',**kwargs)
    def test_duplicate_and_conflict(self):
        e=self.event()
        r=fuse([e,e,self.event(id='2',direction=-1)],'BTC','2026-12-19T20:00:00Z',1)
        self.assertEqual(r['families']['news']['state'],'CONFLICT')
        self.assertFalse(r['support']);self.assertEqual(len(r['rejected']),1)
    def test_future_and_missing(self):
        r=fuse([self.event()],'BTC','2026-12-19T19:00:00Z',1)
        self.assertFalse(r['support']);self.assertEqual(r['families']['pandich']['state'],'MISSING')
    def test_oppose_and_support(self):
        r=fuse([self.event('news',direction=-1),self.event('own')],'BTC','2026-12-19T20:00:00Z',1)
        self.assertEqual(r['support'],['own']);self.assertEqual(r['oppose'],['news'])
if __name__=='__main__':unittest.main()
