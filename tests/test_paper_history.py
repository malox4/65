from pathlib import Path
from tempfile import TemporaryDirectory
import sqlite3
import unittest

from bot.paper_history import SERIES, read_history


class PaperHistoryTests(unittest.TestCase):
    def test_missing_series_is_not_created(self):
        with TemporaryDirectory() as directory:
            self.assertIsNone(read_history(directory, "legacy"))
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_reads_legacy_and_v2_without_changing_either_database(self):
        with TemporaryDirectory() as directory:
            for series in ("legacy", "confirmed-v2"):
                with self.subTest(series=series):
                    path = Path(directory) / SERIES[series]
                    conn = sqlite3.connect(path)
                    try:
                        conn.executescript(
                            "CREATE TABLE account(id INTEGER, equity REAL);"
                            "CREATE TABLE trades(id INTEGER, pnl REAL);"
                            "INSERT INTO account VALUES (1, 2005);"
                            "INSERT INTO trades VALUES (1, 5);"
                        )
                    finally:
                        conn.close()
                    before = path.read_bytes()
                    self.assertEqual(read_history(directory, series)["trades"], [{"id": 1, "pnl": 5}])
                    self.assertEqual(path.read_bytes(), before)
