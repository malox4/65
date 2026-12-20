import unittest
from types import SimpleNamespace
from collections import namedtuple
import pandas as pd
from orbit.learner65 import Learner, FEATURES, decisions
R=namedtuple('R', ['variant','status','end','net_R','net','coin',*FEATURES])
def label(end='2026-12-01T11:00:00Z',net=2.,status='TP'):
    return R('atr',status,end,net,net,'BTC',*[0.]*len(FEATURES))
class LearnerTests(unittest.TestCase):
    def test_future_label_not_visible(self):
        l=Learner()
        for _ in range(40):l.register(label())
        l.advance(pd.Timestamp('2026-12-01T10:00:00Z'))
        self.assertEqual(l.predict(label())['n'],0)
        l.advance(pd.Timestamp('2026-12-01T11:00:00Z'))
        self.assertEqual(l.predict(label())['n'],40)
        self.assertGreater(l.predict(label())['score'],0)
    def test_unclosed_not_learned(self):
        l=Learner();l.register(label(status='OPEN'))
        l.advance(pd.Timestamp('2026-12-02T10:00:00Z'))
        self.assertEqual(l.predict(label())['n'],0)
    def test_loss_suppresses(self):
        l=Learner()
        for _ in range(40):l.register(label(net=-1.))
        l.advance(pd.Timestamp('2026-12-01T11:00:00Z'))
        self.assertLess(l.predict(label())['score'],0)
if __name__=='__main__':unittest.main()
