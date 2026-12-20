"""Offline admission tests: real SQLite connections and the paper worker's entry point."""
import sqlite3
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from bot import paper
from bot.binance import Candle
from bot.signal_quality import quote


class PaperAdmissionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.patch(paper, "DB_PATH", self.directory / "fresh-series.db")
        self.signal_time = int(time.time()) // 900 * 900
        now = self.signal_time + 70
        self.patch(paper.time, "time", lambda: now)
        self.patch(paper, "PAUSED", False)

    def patch(self, obj, name, value):
        ctx = patch.object(obj, name, value)
        self.addCleanup(ctx.stop)
        return ctx.start()

    def item(self, symbol="BTCUSDT", pattern="squeeze", stop=98.0, target=104.0, side=1):
        return dict(symbol=symbol, pattern=pattern, side=side, entryTime=self.signal_time,
                    name="test", letter="A", stop=stop, target=target, paperEligible=True,
                    outcome={"status": "active"})

    def candles(self, symbol, *args, **kwargs):
        stamp = lambda v: datetime.fromtimestamp(v, timezone.utc)
        return [Candle(symbol, "1m", stamp(self.signal_time), 100, 101, 99, 100, 10,
                       stamp(self.signal_time + 59.999))]

    def step_board(self, items):
        board = {"strong": items, "updated": self.signal_time + 10}
        with patch.object(paper, "SCANNER", SimpleNamespace(snapshot=lambda: board)), patch.object(
            paper, "fetch_klines", side_effect=self.candles
        ), patch.object(paper, "_closed_clock", return_value=None):
            paper._step()

    def race(self, items):
        local = threading.local()
        barrier = threading.Barrier(len(items), timeout=12)

        def ticker(*args, **kwargs):
            barrier.wait()
            return self.candles(*args, **kwargs)

        def worker(item):
            local.board = {"strong": [item], "updated": self.signal_time + 10}
            with closing(paper._connect()) as db:
                return paper._take_signals(db, paper._account(db))

        with patch.object(paper, "SCANNER", SimpleNamespace(snapshot=lambda: local.board)), patch.object(
            paper, "fetch_klines", side_effect=ticker
        ), ThreadPoolExecutor(len(items)) as pool:
            list(pool.map(worker, items))

    def assert_ledger(self, n):
        with closing(paper._connect()) as db:
            rows = db.execute("SELECT * FROM trades ORDER BY id").fetchall()
            self.assertEqual(len(rows), n)
            self.assertAlmostEqual(
                paper._account(db)["equity"],
                paper.START_EQUITY - sum(r["entry_fee"] for r in rows if r["status"] == "open")
                + sum(r["pnl"] for r in rows if r["status"] != "open"), places=7,
            )
            return rows

    def test_three_concurrent_repeats_create_one_position_and_one_fee(self):
        self.race([self.item()] * 3)
        self.assert_ledger(1)

    def test_competing_patterns_cannot_double_open_one_symbol(self):
        self.race([self.item(pattern=p) for p in ("squeeze", "double", "head_shoulders")])
        self.assert_ledger(1)

    def test_racing_symbols_share_slot_and_aggregate_exposure(self):
        self.patch(paper, "MAX_OPEN", 1)
        self.race([self.item(s) for s in ("AAAUSDT", "BBBUSDT", "CCCUSDT")])
        self.assert_ledger(1)

    def test_racing_sizes_use_current_equity_and_total_leverage(self):
        self.patch(paper, "MAX_LEVERAGE", 1.0)
        self.race([self.item("AAAUSDT", stop=96, target=109),
                   self.item("BBBUSDT", stop=96, target=109),
                   self.item("CCCUSDT", stop=104, target=91, side=-1)])
        rows = self.assert_ledger(3)
        equity = paper.START_EQUITY - sum(r["entry_fee"] for r in rows)
        self.assertLessEqual(sum(r["notional"] for r in rows), equity * paper.MAX_LEVERAGE + 1e-8)
        self.assertAlmostEqual(sum(r["notional"] for r in rows), equity * paper.MAX_LEVERAGE, places=7)

    def test_three_same_side_racing_entries_respect_planned_risk_cap(self):
        self.race([self.item(s, stop=96, target=109) for s in ("AAAUSDT", "BBBUSDT", "CCCUSDT")])
        rows = self.assert_ledger(2)
        equity = paper.START_EQUITY - sum(r["entry_fee"] for r in rows)
        cap = equity * 2 * paper.RISK_FRACTION
        _, unit_risk, _ = quote(1, 100.0, 96, 109)
        planned = sum(r["qty"] * unit_risk for r in rows)
        self.assertAlmostEqual(planned, cap, places=7)
        # Reporting uses the same fill/stop/fee convention, including the entry fee.
        snap = paper.snapshot()
        self.assertEqual(snap["maxSameSideRiskFraction"], 2 * paper.RISK_FRACTION)
        self.assertAlmostEqual(snap["openPlannedStopRisk"]["long"], planned, places=7)
        self.assertEqual(snap["openPlannedStopRisk"]["short"], 0)

    def test_opposite_side_has_own_budget_but_does_not_net_same_side_risk(self):
        self.patch(paper, "MAX_OPEN", 5)
        self.step_board([
            self.item("SHORTUSDT", stop=104, target=91, side=-1),
            *[self.item(s, stop=96, target=109) for s in ("AAAUSDT", "BBBUSDT", "CCCUSDT")],
        ])
        rows = self.assert_ledger(3)
        self.assertEqual(sorted(r["side"] for r in rows), ["long", "long", "short"])

    def test_closing_position_frees_same_side_budget(self):
        self.step_board([self.item("AAAUSDT", stop=96, target=109),
                         self.item("BBBUSDT", stop=96, target=109)])
        self.assert_ledger(2)
        self.step_board([self.item("CCCUSDT", stop=96, target=109)])
        self.assert_ledger(2)
        with closing(paper._connect()) as db:
            paper._close(db, paper._open_trade(db), "target", 109)
        self.step_board([self.item("DDDUSDT", stop=96, target=109)])
        self.assert_ledger(3)

    def test_daily_limit_serialized_and_applies_after_closing(self):
        self.patch(paper, "DAY_TRADE_MAX", 1)
        self.race([self.item(s) for s in ("AAAUSDT", "BBBUSDT")])
        self.assert_ledger(1)
        with closing(paper._connect()) as db:
            paper._close(db, paper._open_trade(db), "target", 104)
        self.step_board([self.item("CCCUSDT")])
        self.assert_ledger(1)

    def test_fee_inclusive_risk_and_per_trade_cap(self):
        first = self.item(stop=96, target=109)
        second = self.item("ETHUSDT", stop=99.7, target=102)
        self.step_board([first, second])
        a, b = self.assert_ledger(2)
        _, risk, _ = quote(1, 100.0, first["stop"], first["target"])
        self.assertAlmostEqual(a["qty"] * risk, paper.START_EQUITY * paper.RISK_FRACTION, places=7)
        equity = paper.START_EQUITY - a["entry_fee"] - b["entry_fee"]
        self.assertAlmostEqual(b["notional"], equity * paper.MAX_TRADE_LEVERAGE, places=7)

    def test_unrelated_constraint_rolls_back_position_and_fee(self):
        with closing(paper._connect()) as db:
            db.execute("CREATE TRIGGER sentinel BEFORE INSERT ON trades BEGIN "
                       "SELECT RAISE(ABORT, 'unexpected test constraint'); END")
            with self.assertRaisesRegex(sqlite3.IntegrityError, "unexpected test constraint"):
                self.step_board([self.item()])
        self.assert_ledger(0)

    def test_below_equity_floor_cannot_add_even_when_already_open(self):
        self.step_board([self.item()])
        with closing(paper._connect()) as db:
            db.execute("UPDATE account SET equity = 14.99")
            db.commit()
        self.step_board([self.item("ETHUSDT")])
        with closing(paper._connect()) as db:
            self.assertEqual(len(paper._open_trades(db)), 1)
            self.assertAlmostEqual(paper._account(db)["equity"], 14.99)

    def test_historical_ledger_remains_queryable_and_identical(self):
        # Both predecessor filenames may exist alongside a future paper series.
        previous = [self.directory / name for name in ("paper.db", "paper_confirmed_v2.db")]
        for old in previous:
            with closing(sqlite3.connect(old)) as db:
                db.execute("CREATE TABLE trades (id INTEGER PRIMARY KEY, pnl REAL)")
                db.execute("INSERT INTO trades VALUES (123, -1.25)")
                db.commit()
        original = [db.read_bytes() for db in previous]
        self.step_board([self.item()] * 3)
        self.assert_ledger(1)
        for old, earlier in zip(previous, original):
            with closing(sqlite3.connect(old.as_uri() + "?mode=ro", uri=True)) as reader:
                self.assertEqual(reader.execute("SELECT id, pnl FROM trades").fetchall(), [(123, -1.25)])
            self.assertEqual(old.read_bytes(), earlier)


if __name__ == "__main__":
    unittest.main()

