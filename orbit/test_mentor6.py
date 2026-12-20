import unittest,pandas as pd
from types import SimpleNamespace
from orbit.mentor6_agent import MentorEvidence
class TestMentor(unittest.TestCase):
 def test_only_closed_and_exact_profile(self):
  l=MentorEvidence();t=pd.Timestamp('2026-11-01',tz='UTC')
  r=SimpleNamespace(coin='BTC',tf=5,strategy='rule',side=1,mix='mix',t=t,end=t+pd.Timedelta(hours=1),net=10.)
  l.observe(r);l.observe(r)
  l.advance(t);self.assertEqual(l.assess(r)['n'],0)
  l.advance(r.end);self.assertEqual(l.assess(r)['n'],1)
  r.tf=15;self.assertEqual(l.assess(r)['n'],0)
if __name__=='__main__':unittest.main()
