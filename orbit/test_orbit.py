import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from . import engine as e
from . import __main__ as app


class TestOrbit(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        db=patch.object(app,'DB',Path(tmp.name)/'test.db')
        db.start()
        self.addCleanup(db.stop)
        self.rev=0

    def call(self,op,**kwargs):
        st=app.process(dict(op=op,rev=self.rev,**kwargs))
        self.rev=st['rev']
        return st

    def test_examples(self):
        d=e.evaluate(e.DEFAULT)
        self.assertEqual((d['ev'],d['win'],d['loss']),(1.9,5.5,-3.5))
        self.assertEqual(e.evaluate(dict(e.DEFAULT,prob=35))['ev'],-.35)
        self.assertIsNone(self.call('WAIT')['orders'][0]['net'])

    def test_gate(self):
        for kw in [dict(allowed=False),dict(drawdown=10),dict(exposure=30),
                   dict(risk=.01),dict(slip=2),dict(prob=35)]:
            self.assertEqual(e.evaluate(dict(e.DEFAULT,**kw))['verdict'],'WAIT')
        self.call('pause')
        self.assertIsNone(self.call('SL')['active'])
        with self.assertRaises(ValueError):
            app.process(dict(op='pause',rev=0))

    def test_independent(self):
        for op,net in [('TP',5.5),('SL',-3.5)]:
            s=self.call(op)
            with self.assertRaises(ValueError):
                self.call(op)
            with patch.object(app.time,'time',return_value=s['active']['start']+10):
                closed=self.call('get')
            self.assertEqual(closed['orders'][0]['net'],net)
        self.assertEqual(len(closed['orders']),2)

    def test_data(self):
        data=self.call('get')['data']
        self.assertEqual(data['rejected'],1)
        self.assertEqual(len(app.process(dict(op='raw'))),901)
        self.assertAlmostEqual(sum(data['fan']['groups']),100)
        valid,audit,gaps=e.guardian([[0,100,100],[1,100,100],[1,100,100],[2,100,100],[9,100,100],[10,102,100],['x',0,0]])
        self.assertEqual((len(valid),gaps),(4,1))

    def test_research(self):
        self.call('csv',rows=[[i,100,100] for i in range(400)])
        r=self.call('run')['runs'][0]
        self.assertFalse(r['approved'])
        with self.assertRaises(ValueError):
            self.call('promote')
        self.assertIsNone(self.call('TP')['active'])

    def test_no_future_selection(self):
        prices=[x[1] for x in e.guardian(e.simulate())[0]]
        before=e.research(prices,0,[0,16])
        after=e.research(prices[:675]+[100]*225,0,[0,16])
        self.assertEqual(before['candidate'],after['candidate'])
        self.assertEqual(before['stages'][:2],after['stages'][:2])
