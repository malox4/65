import sqlite3
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from bot import paper
from bot.binance import Candle
from bot.observe import outcome, simulate, summary
from bot.research.indicators import Series
from bot.signal_quality import confirmed, quote, signal_key


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.signal = {"pattern": "squeeze", "h1": 1, "h4": 1, "btc_h1": 0, "atr_rank": 0.8}

    def test_no_soft_entries(self):
        self.assertTrue(confirmed(self.signal))
        for values in ({"h4": 0}, {"h1": -1}, {"btc_h1": -1}, {"atr_rank": 0.74}, {"pattern": "order_block"}):
            self.assertFalse(confirmed({**self.signal, **values}))

    def test_cost_and_direction(self):
        self.assertIsNotNone(quote(1, 100, 98, 104))
        self.assertIsNotNone(quote(-1, 100, 102, 96))
        self.assertIsNone(quote(1, 100, 102, 104))
        self.assertIsNone(quote(1, 100, 99.7, 100.5))
        self.assertIsNotNone(quote(1, 100, 99.7, 100.5, strict=False))

    def test_stop_first_at_worse_open_and_window_dedup(self):
        series = Series([(900, 100, 105, 97, 100, 0, 0), (960, 96, 97, 95, 96, 0, 0)], 60)
        fill, risk, _ = quote(1, 100, 98, 104)
        self.assertEqual(outcome(series, 0, 1, fill, 98, 104, risk)[0], "stop")
        self.assertLess(outcome(series, 1, 1, fill, 98, 104, risk)[1], -1)
        signal = dict(self.signal, symbol="BTCUSDT", side=1, entry_time=900, entry=100, stop=98, risk=2)
        result = simulate(series, [signal, signal], 900, 1800, True)
        self.assertEqual(len(result), 1)
        self.assertEqual(summary(result)["closed"], 1)


class PaperTests(unittest.TestCase):
    def test_one_signal_even_after_close_and_same_commission(self):
        with tempfile.TemporaryDirectory() as directory:
            old = Path(directory, "paper.db")
            old.write_bytes(b"unchanged")
            with patch.object(paper, "DB_PATH", Path(directory, "paper_confirmed_v2.db")):
                with paper._connect() as connection:
                    when = int(time.time()) // 900 * 900
                    item = {"symbol": "BTCUSDT", "side": 1, "pattern": "squeeze", "paperEligible": True,
                            "entryTime": when, "name": "squeeze", "letter": "A", "stop": 98, "target": 104,
                            "outcome": {"status": "active"}}
                    board = {"updated": when + 10, "strong": [item, item]}
                    account = paper._adopt_strategy(connection, paper._account(connection))
                    bar = Candle("BTCUSDT", "1m", datetime.fromtimestamp(when, timezone.utc),
                                 100, 101, 99, 100, 10,
                                 datetime.fromtimestamp(when + 59.999, timezone.utc))
                    with patch.object(paper, "SCANNER", SimpleNamespace(snapshot=lambda: board)), patch.object(
                            paper.time, "time", return_value=when + 70), patch.object(
                            paper, "fetch_klines", return_value=[bar]):
                        paper._take_signals(connection, account)
                        position = paper._open_trade(connection)
                        self.assertIsNotNone(position)
                        paper._close(connection, position, "target", 104)
                        paper._close(connection, position, "target", 104)
                        paper._take_signals(connection, account)
                    rows = connection.execute("SELECT signal_id, pnl, entry_fee FROM trades").fetchall()
                    self.assertEqual(len(rows), 1)
                    self.assertEqual(rows[0]["signal_id"], signal_key("BTCUSDT", "squeeze", 1, when))
                    self.assertAlmostEqual(paper._account(connection)["equity"] - paper.START_EQUITY, rows[0]["pnl"])
                    self.assertGreater(rows[0]["entry_fee"], 0)
            self.assertEqual(old.read_bytes(), b"unchanged")


if __name__ == "__main__":
    unittest.main()
