"""Extended observation coverage and deterministic, clustered uncertainty."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_DEFLATED, ZipFile

from bot import observe as o
from bot.observe_archive import _day, _parts, load_spot

DAY = "2026-01-03"
START = o.stamp(f"{DAY}T00:00:00Z")


def write_day(root, symbol="BTCUSDT", scale=10**6, omit=None):
    name = f"{symbol}-1m-{DAY}"
    path = root / f"{name}.zip"
    with ZipFile(path, "w", compression=ZIP_DEFLATED) as z:
        with z.open(f"{name}.csv", "w") as out:
            for i in range(1440):
                if i == omit:
                    continue
                t = (START + i * 60) * scale
                price = 100 + (i % 15)
                row = f"{t},{price},{price+1},{price-1},{price},2,{t + 60*scale-1},{2*price},1,0,0,0\n"
                out.write(row.encode("ascii"))
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    path.with_name(f"{path.name}.CHECKSUM").write_text(f"{sha}  {path.name}\n", encoding="ascii")
    return path


class ArchiveTests(unittest.TestCase):
    def test_daily_aggregation_uses_closed_intervals_in_either_time_unit(self):
        for scale in (10**3, 10**6):
            with self.subTest(scale=scale), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                zip_name = write_day(root, scale=scale).name
                subs, manifest = load_spot(root, "btcusdt", {"1m": (60, START + 900), "15m": (900, START)},
                                           START + 1860)
                self.assertEqual(len(subs["1m"]), 16)
                stream = subs["15m"]
                self.assertEqual(len(stream), 2)
                self.assertEqual((stream.open[0], stream.high[0], stream.low[0], stream.close[0],
                                  stream.volume[0], stream.quote[0]), (100, 115, 99, 114, 30, 3210))
                self.assertEqual(manifest[0]["file"], zip_name)
                self.assertIn("/data/spot/daily/klines/", manifest[0]["provider_path"])

    def test_bad_checksum_and_verified_but_incomplete_data_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = write_day(root)
            with path.open("ab") as f:
                f.write(b"x")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                load_spot(root, "BTCUSDT", {"1m": (60, START)}, START + 900)
            write_day(root, omit=40)
            with self.assertRaisesRegex(ValueError, "missing, duplicated or invalid minute"):
                load_spot(root, "BTCUSDT", {"1m": (60, START)}, START + 900)

    def test_monthly_preferred_without_duplicate_daily_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "BTCUSDT-1m-2026-01.zip").touch()
            parts = _parts(root, "BTCUSDT", START, START + 2 * o.SECONDS_PER_DAY)
            self.assertEqual([i[:2] for i in parts], [("monthly", "2026-01")])
            self.assertEqual(parts[0][2], _day(o.stamp("2026-01-01T00:00:00Z")))

    def test_replay_archive_uses_btc_context_and_reports_missing_symbols_without_network(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            write_day(root)
            write_day(root, "SOLUSDT")
            args = ["observe", "--start", DAY + "T00:00:00Z", "--end", DAY + "T12:00:00Z",
                    "--symbols", "solusdt,ethusdt", "--archive-dir", temp]
            out = io.StringIO()
            with patch("sys.argv", args), patch.object(o, "WARMUP_DAYS", 0), patch.object(
                o, "urlopen", side_effect=AssertionError("archive mode must not use the network")
            ), contextlib.redirect_stdout(out):
                o.main()
            report = json.loads(out.getvalue())
            self.assertEqual(report["status"], "incomplete")
            self.assertTrue(report["btc_context_included"])
            self.assertEqual(report["requested_symbols"], ["SOLUSDT", "ETHUSDT"])
            self.assertEqual(report["symbols"], ["SOLUSDT"])
            self.assertEqual(report["coverage"], {"requested": 2, "included": 1, "excluded": 1})
            self.assertEqual(set(report["archive_manifest"]), {"BTCUSDT", "SOLUSDT"})
            self.assertIn("missing 1 archive part", report["errors"]["ETHUSDT/replay"])
            self.assertIn("ETHUSDT", report["excluded_symbols"])

    def test_public_api_supports_btc_context_for_a_non_btc_universe(self):
        from bot.research.indicators import Series

        def series(symbol, interval, start, end):
            self.assertEqual(symbol, "BTCUSDT")
            self.assertIn(interval, ("15m", "1h"))
            return Series([(start, 100, 101, 99, 100, 1, 100)], o.STEPS[interval])
        with patch.object(o, "public_series", wraps=o.public_series) as fake:
            def load(symbol, interval, start, end):
                if symbol != "BTCUSDT":
                    raise OSError("data unavailable")
                return series(symbol, interval, start, end)
            fake.side_effect = load
            report = o.run(START, START + 900, ("SOLUSDT",))
        self.assertTrue(report["btc_context_included"])
        self.assertEqual(report["symbols"], [])
        self.assertEqual(report["excluded_symbols"], {"SOLUSDT": "incomplete or invalid inputs"})
        self.assertIn("SOLUSDT/1m", report["errors"])


class CoverageAndConfidenceTests(unittest.TestCase):
    def test_opt_in_scanner_and_56_days_end_to_end_argument_parsing(self):
        start = START
        end = start + o.MAX_ARCHIVE_DAYS * o.SECONDS_PER_DAY
        args = ["observe", "--start", o.utc(start), "--end", o.utc(end), "--universe", "scanner",
                "--archive-dir"]
        with tempfile.TemporaryDirectory() as temp, patch("sys.argv", args + [temp]), contextlib.redirect_stdout(
            io.StringIO()
        ), patch.object(o, "run", return_value={}) as run:
            o.main()
            run.assert_called_once_with(start, end, o.PAIRS, archive_dir=Path(temp))
            self.assertEqual(len(o.PAIRS), 50)
            o._check_window(start, end, o.PAIRS, Path(temp))
        with self.assertRaisesRegex(ValueError, "live API is capped"):
            o.run(start, end, o.PAIRS)
        with self.assertRaisesRegex(ValueError, "56 days"):
            o._check_window(start, end + 900, o.PAIRS, Path("."))
        with self.assertRaisesRegex(ValueError, "USDT symbol"):
            o.run(start, start + 900, ("../not-a-symbol",), archive_dir=Path("."))

    def test_same_utc_day_across_assets_is_one_cluster(self):
        trade = lambda i, j, r: {"key": f"{i}:{j}", "closed": START + i * o.SECONDS_PER_DAY, "r": r}
        thin = o.summary([trade(0, i, 1) for i in range(50)])["mean_r_ci95"]
        self.assertEqual(thin["utc_exit_days"], 1)
        self.assertEqual(thin["status"], "insufficient_sample")
        self.assertIsNone(thin["low"])
        balanced = [trade(i, j, (1 if i < 5 else -1)) for i in range(10) for j in range(5)]
        interval = o.summary(balanced)["mean_r_ci95"]
        self.assertEqual(interval, o.summary(balanced[::-1])["mean_r_ci95"])
        self.assertEqual((interval["status"], interval["resolved_trades"], interval["utc_exit_days"]),
                         ("estimated", 50, 10))
        self.assertLessEqual(interval["low"], -.4)
        self.assertGreaterEqual(interval["high"], .4)


if __name__ == "__main__":
    unittest.main()
