import unittest
import numpy as np
from .mix import confluence, outcomes, stats, test as simulate


class MixTests(unittest.TestCase):
    def test_no_signal_from_future_or_stale_votes(self):
        a=np.array([1,0,0,0,-1,0,0,0])
        b=np.array([0,0,1,0,1,0,0,-1])
        np.testing.assert_array_equal(confluence(a,b),[0,0,1,0,0,0,0,0])
        for j in range(3,len(a)):
            np.testing.assert_array_equal(confluence(a[:j],b[:j]),confluence(a,b)[:j])

    def test_reversal_replaces_old_vote(self):
        a=np.array([1,-1,0,0,0])
        b=np.array([0,0,1,-1,0])
        np.testing.assert_array_equal(confluence(a,b),[0,0,0,-1,0])

    def test_next_open_and_stop_first(self):
        data=np.tile([0.,100,100,100,100,500],(2100,1))
        data[2000,4]=80
        data[2001,2:4]=[104,96]
        positions=outcomes(data,np.ones(len(data)))
        for side in (-1,1):
            signals=np.zeros(len(data))
            signals[2000]=side
            orders=simulate(signals,positions)
            self.assertEqual(orders[0][:4],(2000,side,2001,-1))
            self.assertAlmostEqual(orders[0][4],.1/1.5)
            self.assertEqual(stats(orders)[2],-1.06667)

    def test_nonoverlap_and_timeout(self):
        data=np.tile([0.,100,100,100,100,500],(2100,1))
        signals=np.ones(len(data))
        orders=simulate(signals,outcomes(data,np.ones(len(data))))
        self.assertEqual([o[0] for o in orders],[2000,2032,2064])
        self.assertEqual(orders[-1][2],2096)
