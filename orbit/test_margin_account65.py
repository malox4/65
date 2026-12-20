import unittest,tempfile
from dataclasses import replace
from orbit.margin_account65 import account_snapshot,MarkedPosition,initialize
class AccountTest(unittest.TestCase):
    def test_mark_math(self):
        p=MarkedPosition('TEST',1,4,100,99,'2026-12-20T10:00:00Z',.005,funding_cash=-.1,fee_reserve=.2)
        z=account_snapshot(300,[p],'2026-12-20T10:00:30Z')
        self.assertAlmostEqual(z['equity'],295.7)
        self.assertAlmostEqual(z['initial_margin'],19.8)
        self.assertFalse(z['maintenance_breach'])
        self.assertTrue(account_snapshot(3,[p],'2026-12-20T10:00:30Z')['maintenance_breach'])
        with self.assertRaises(ValueError):account_snapshot(300,[p],'2026-12-20T10:03:00Z')
        with self.assertRaises(ValueError):account_snapshot(300,[replace(p,maintenance_rate=0)],'2026-12-20T10:00:30Z')
    def test_no_reset(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            path=d+'/a.db';self.assertEqual(initialize(path)['wallet'],300)
            with sqlite3.connect(path) as db:db.execute('UPDATE paper_account SET wallet=290')
            self.assertEqual(initialize(path)['wallet'],290)
if __name__=='__main__':unittest.main()
