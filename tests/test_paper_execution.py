import json
from unittest import TestCase
from unittest.mock import patch

from bot.execution import ENTRY_STEP, FEE, SLIPPAGE, entry_quote, exit_on_bar, quote, unit_pnl
from bot.observe import public_series, simulate
from bot.research.indicators import Series
from bot.strategy import HOLD_HOURS


def bars(rows):
    return Series([(*row, 1., 1.) for row in rows], ENTRY_STEP)


def setup(side=1):
    return dict(symbol="TESTUSDT", pattern="double", side=side, entry=100., stop=98. if side == 1 else 102.,
                risk=2., h1=1, h4=1, btc_h1=1, atr_rank=.9, entry_time=900)


class ExecutionTests(TestCase):
    def test_first_exact_minute_only_and_closed(self):
        for bad in [(900, 900, 959), (900, 960, 1020), (900, 900, 1020), (901, 901, 961)]:
            sig, bar, now = bad
            self.assertIsNone(entry_quote(sig, bar, 100., now, 1, 98., 104.))
        got = entry_quote(900, 900, 101., 960, 1, 99., 105.)
        self.assertEqual(got, quote(1, 101., 99., 105.))
        self.assertEqual(got, entry_quote(900, 900, 101., 1019, 1, 99., 105.))

    def test_cost_once_and_adverse_gap_both_directions(self):
        costs = FEE * (100. + 101.)
        self.assertAlmostEqual(unit_pnl(1, 100., 101.), 1. - costs)
        self.assertAlmostEqual(unit_pnl(-1, 100., 101.), -1. - costs)
        self.assertEqual(exit_on_bar(1, 98., 104., 96., 105., 95., 100.), ("stop", 96. * (1. - SLIPPAGE)))
        self.assertEqual(exit_on_bar(-1, 102., 96., 104., 105., 95., 100.), ("stop", 104. * (1. + SLIPPAGE)))
        self.assertEqual(exit_on_bar(-1, 102., 96., 100., 101., 95., 100., timed=True), ("target", 96. * (1. + SLIPPAGE)))
        with self.assertRaises(ValueError):
            exit_on_bar(1, 98., 104., 100., 90., 80., 82.)

    def test_replay_matches_pure_contract_and_excludes_entry_extremes(self):
        for side in (-1, 1):
            s = setup(side)
            tp = 100. + side * 4.
            series = bars([(900, 100., 110., 90., 100.), (960, 100., 105., 95., 100.)])
            got = simulate(series, [s], 900, 1020, True)[0]
            fill, risk, _ = entry_quote(900, 900, 100., 960, side, s['stop'], tp)
            status, px = exit_on_bar(side, s['stop'], tp, 100., 105., 95., 100.)
            self.assertEqual(got['filled_at'], 960)
            self.assertEqual(got['closed'], 1020)
            self.assertEqual(got['status'], status)
            self.assertAlmostEqual(got['r'], unit_pnl(side, fill, px) / risk)
            # The second bar exists in supplied data, but was not known at cutoff.
            self.assertEqual(simulate(series, [s], 900, 960, True)[0]['status'], 'open')
            self.assertEqual(simulate(series, [s], 900, 959, True), [])

    def test_replay_refuses_substitute_or_fabricate_missing_minute(self):
        s = setup()
        series = bars([(960, 100., 101., 99., 100.)])
        self.assertEqual(simulate(series, [s], 900, 1080, True), [])
        gap = bars([(900, 100., 101., 99., 100.), (1020, 100., 101., 99., 100.)])
        with self.assertRaisesRegex(ValueError, "missing first"):
            simulate(gap, [s], 900, 1080, True)

    def test_expiry_exactly_at_model_horizon_after_fill(self):
        count = HOLD_HOURS * 3600 // ENTRY_STEP
        series = bars([(900 + i * 60, 100., 101., 99., 100.) for i in range(1 + count)])
        end = 960 + count * 60
        self.assertEqual(simulate(series, [setup()], 900, end-1, True)[0]["status"], "open")
        closed = simulate(series, [setup()], 900, end, True)[0]
        self.assertEqual((closed["status"], closed["closed"]), ("time", end))

    def test_public_minutes_use_spot_and_validate_first_bar(self):
        import io
        def op(url, timeout):
            self.assertIn("data-api.binance.vision/api/v3/klines", url)
            self.assertIn("interval=1m", url)
            return io.BytesIO(json.dumps([[900000, "100", "101", "99", "100", 2, 959999, 200],
                                           [960000, "100", "101", "99", "100", 2, 1019999, 200]]).encode())
        with patch("bot.observe.urlopen", op):
            self.assertEqual(len(public_series("TESTUSDT", "1m", 900, 1020)), 2)
            with self.assertRaisesRegex(ValueError, "incomplete"):
                public_series("TESTUSDT", "1m", 840, 1020)
