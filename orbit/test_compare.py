import json
import random
import unittest
from pathlib import Path
from .compare import close_position, replay, trend, STEP
from .__main__ import process


class ComparisonTests(unittest.TestCase):
    def test_stop_before_target(self):
        for d in [-1,1]:
            order=dict(i=0,side=d,entry=100,risk=1,rr=2,limit=32)
            self.assertEqual(close_position(order,1,(0,100,103,97,100,1)),-1)
            bar=(0,100,100.5,99.5,100.25,1)
            self.assertIsNone(close_position(order,31,bar))
            self.assertEqual(close_position(order,32,bar),d*.25)

    def test_completed_hour_only(self):
        bars=[(i*STEP,1,3,1,1+i//4,1) for i in range(10)]
        self.assertEqual(trend(bars,4),[0]*4+[-1]*4+[1]*2)

    def test_reject_misaligned_reference(self):
        with self.assertRaises(ValueError):
            replay([(0,1,2,1,1,1)],[(STEP,1,2,1,1,1)])

    def test_future_bars_cannot_change_past_entries(self):
        rng=random.Random(5)
        bars=[]
        price=100
        for i in range(2500):
            c=price+rng.uniform(-1,1)
            bars.append((i*STEP,price,max(price,c)+.2,min(price,c)-.2,c,rng.random()))
            price=c
        def entries(data):
            base,events=replay(data,data)
            return ({i:v for i,v in base.items() if i<2300},
                    [(x['i'],x['side'],x['name'],x['risk']) for x in events if x['i']<2300])
        before=entries(bars[:2300])
        self.assertTrue(before[1])
        self.assertEqual(before,entries(bars))

    def test_report(self):
        report=process({'op':'comparison'})
        for k in ('BTC','ETH'):
            item=report[k]
            self.assertEqual(len(item['rows']),4)
            self.assertEqual(len(item['pro']),item['rows'][0]['long']+item['rows'][0]['short'])
            for r in item['rows']:
                self.assertLessEqual(r['match'],r['long'])
                self.assertLessEqual(r['conflict'],r['short'])
                self.assertLessEqual(r['net'],r['gross'])
