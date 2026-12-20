from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from bot import paper
from bot.binance import Candle


def candle(start, o, h, l, c):
    stamp = lambda t: datetime.fromtimestamp(t, timezone.utc)
    return Candle("BTCUSDT", "1m", stamp(start), o, h, l, c, 10, stamp(start + 59.999))


class PaperModelPathTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        db_path = patch.object(paper, "DB_PATH", Path(directory.name, "model.db"))
        db_path.start()
        self.addCleanup(db_path.stop)
        self.connection = paper._connect()
        self.addCleanup(self.connection.close)
        self.account = paper._adopt_strategy(self.connection, paper._account(self.connection))
        self.t = int(datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0).timestamp())
        self.item = dict(symbol="BTCUSDT", side=1, pattern="squeeze", paperEligible=True,
                         entryTime=self.t, paperSeenAt=self.t + 10, name="squeeze", letter="A",
                         stop=98, target=104, outcome={"status": "active"})

    def run_entry(self, clock, bar):
        board = {"updated": self.t + 10, "strong": [self.item]}
        with patch.object(paper, "SCANNER", SimpleNamespace(snapshot=lambda: board)), patch.object(
            paper.time, "time", return_value=clock
        ), patch.object(paper, "fetch_klines", return_value=[bar]) as feed:
            note = paper._take_signals(self.connection, self.account)
        return note, feed

    def test_exact_minute_and_no_late_or_retrospective_entry(self):
        bar = candle(self.t, 100, 105, 97, 100)
        for clock, seen in [(self.t + 59, self.t + 10), (self.t + 120, self.t + 10),
                            (self.t + 70, self.t + 60)]:
            with self.subTest(clock=clock, seen=seen):
                self.item["paperSeenAt"] = seen
                _, feed = self.run_entry(clock, bar)
                feed.assert_not_called()
                self.assertIsNone(paper._open_trade(self.connection))
        self.item["paperSeenAt"] = self.t + 20
        self.run_entry(self.t + 70, candle(self.t - 60, 100, 105, 97, 100))
        self.assertIsNone(paper._open_trade(self.connection))
        _, feed = self.run_entry(self.t + 70, bar)
        feed.assert_called_once_with("BTCUSDT", "1m", 1,
                                     end_time=(self.t + 60) * 1000 - 1, market="spot")
        position = paper._open_trade(self.connection)
        self.assertEqual(position["entryTime"], self.t + 60)
        self.assertAlmostEqual(position["entry"], 100.01)
        self.assertEqual(paper._manage_closed(self.connection, position, self.t + 70)[1], True)
        self.assertIsNotNone(paper._open_trade(self.connection))

    def test_missing_exit_bar_is_not_skipped_and_stop_wins_collision(self):
        self.run_entry(self.t + 70, candle(self.t, 100, 105, 97, 100))
        position = paper._open_trade(self.connection)
        with patch.object(paper, "fetch_klines", return_value=[candle(self.t + 120, 100, 105, 97, 101)]):
            self.assertEqual(paper._manage_closed(self.connection, position, self.t + 180), (None, False))
        self.assertIsNotNone(paper._open_trade(self.connection))
        with patch.object(paper, "fetch_klines", return_value=[candle(self.t + 60, 97, 105, 96, 100)]):
            self.assertEqual(paper._manage_closed(self.connection, position, self.t + 120), (100, True))
        trade = self.connection.execute("SELECT status, exit_price, pnl FROM trades").fetchone()
        self.assertEqual(trade["status"], "stop")
        self.assertAlmostEqual(trade["exit_price"], 97 * (1 - paper.SLIPPAGE))
        self.assertLess(trade["pnl"], -1 * position["qty"])
