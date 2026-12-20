import unittest
import numpy as np
from orbit.repo50_individual import kernel,outcomes,stats,selectable
class IndividualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.lib=kernel()
    def test_same_bar_stop_priority(self):
        o=np.array([100.,100.,100.]);h=np.array([100.,104.,100.]);l=np.array([100.,98.,100.]);a=np.ones(3)
        e,r,net,sl,tp=outcomes(self.lib,o,h,l,a,1,1.,3.)
        self.assertEqual(e[1],2)
        self.assertLess(net[1],0)
        self.assertAlmostEqual(net[1],-.0122)
    def test_split_does_not_credit_future(self):
        ids=np.array([1,2,4]);E=np.array([-1,3,4,-1,7,-1,-1]);R=np.array([np.nan,1.,1.,np.nan,2.,np.nan,np.nan]);stop=np.ones(7)
        z=stats(ids,E,R,stop,1,5)
        self.assertEqual(z['n'],1);self.assertEqual(z['open'],1)
    def test_validation_gate(self):
        a={'n':30,'score':.1};b={'n':10,'mean_R':.1,'score':0.}
        self.assertTrue(selectable(a,b));self.assertFalse(selectable(a,{**b,'n':9}))
if __name__=='__main__':unittest.main()
