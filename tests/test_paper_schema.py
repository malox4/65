"""Exercise versioned initialization through the actual paper connection."""
import sqlite3
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from bot import paper
from bot.paper_schema import SCHEMA_VERSION


_V0 = """
CREATE TABLE account (
    id INTEGER PRIMARY KEY CHECK(id = 1), equity REAL NOT NULL,
    day TEXT NOT NULL, day_start REAL NOT NULL
);
CREATE TABLE trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT, side TEXT NOT NULL, status TEXT NOT NULL,
    reason TEXT NOT NULL, entry REAL NOT NULL, stop REAL NOT NULL, target REAL NOT NULL,
    qty REAL NOT NULL, notional REAL NOT NULL, leverage REAL NOT NULL,
    opened_at TEXT NOT NULL, entry_time INTEGER NOT NULL,
    closed_at TEXT, exit_price REAL, pnl REAL
);
INSERT INTO account VALUES (1, 1836.75, '2026-12-19', 1999.0);
INSERT INTO trades VALUES
    (23, 'long', 'open', 'preserve', 101.0, 98.0, 106.0, 2.0, 202.0, .11,
     '2026-12-19T13:00:00+00:00', 1797685200, NULL, NULL, NULL),
    (24, 'short', 'stop', 'preserve', 100.0, 103.0, 95.0, 2.0, 200.0, .11,
     '2026-12-19T12:00:00+00:00', 1797681600,
     '2026-12-19T12:01:00+00:00', 104.0, -8.3);
"""


class PaperSchemaTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.path = self.directory / "active-paper.db"
        set_path = patch.object(paper, "DB_PATH", self.path)
        set_path.start()
        self.addCleanup(set_path.stop)

    def make_v0(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(_V0)

    def test_fresh_concurrent_connections_create_one_versioned_account(self):
        schedule = threading.Barrier(5, timeout=10)

        def connect(_):
            schedule.wait()
            with closing(paper._connect()) as db:
                return (db.execute("PRAGMA user_version").fetchone()[0],
                        db.execute("SELECT COUNT(*), SUM(equity) FROM account").fetchone()[:])

        with ThreadPoolExecutor(5) as pool:
            observed = list(pool.map(connect, range(5)))
        self.assertEqual(observed, [(SCHEMA_VERSION, (1, paper.START_EQUITY))] * 5)

    def test_v0_migration_keeps_history_and_balance_on_reopen(self):
        self.make_v0()
        with closing(paper._connect()) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(paper._account(db)["equity"], 1836.75)
            self.assertEqual(paper._account(db)["day_start"], 1999.0)
            self.assertEqual(paper._adopt_strategy(db, paper._account(db))["equity"], 1836.75)
            fields = db.execute(
                "SELECT id, side, status, pnl, symbol, signal_id, entry_fee FROM trades ORDER BY id",
            ).fetchall()
            self.assertEqual([tuple(row) for row in fields], [
                (23, "long", "open", None, "BTCUSDT", None, None),
                (24, "short", "stop", -8.3, "BTCUSDT", None, None),
            ])
            db.execute("UPDATE trades SET signal_id = 'same signal' WHERE id = 23")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE trades SET signal_id = 'same signal' WHERE id = 24")
            db.commit()

        with closing(paper._connect()) as db:
            self.assertEqual(paper._account(db)["equity"], 1836.75)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM trades").fetchone()[0], 2)
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)

    def test_failed_migration_rolls_back_schema_and_never_discards_history(self):
        self.make_v0()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("ALTER TABLE trades ADD COLUMN signal_id TEXT")
            db.execute("UPDATE trades SET signal_id = 'duplicate'")
            db.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            paper._connect()
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertNotIn("symbol", {row[1] for row in db.execute("PRAGMA table_info(trades)")})
            self.assertNotIn("strategy", {row[1] for row in db.execute("PRAGMA table_info(account)")})
            self.assertEqual(db.execute("SELECT COUNT(*) FROM trades WHERE signal_id = 'duplicate'")
                             .fetchone()[0], 2)

    def test_newer_schema_rejected_without_editing_database(self):
        future = SCHEMA_VERSION + 1
        with closing(sqlite3.connect(self.path)) as db:
            db.execute(f"PRAGMA user_version = {future}")
        original = self.path.read_bytes()
        with self.assertRaisesRegex(RuntimeError, "Unsupported paper database schema version"):
            paper._connect()
        self.assertEqual(self.path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()

