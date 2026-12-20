from contextlib import redirect_stdout
import csv
from datetime import date
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from orbit import fleet65_archive as A


def zip_value(spec, *, skip=None, change=None, wrong_member=False, price=100):
    raw = io.StringIO(newline="")
    writer = csv.writer(raw)
    writer.writerow(A.HEADER)
    for index in range(spec.rows):
        if skip == index:
            continue
        stamp = A.utc_ms(spec.start) + index * A.MINUTE_MS
        row = [stamp, price, price + 1, price - 1, price, 2, stamp + A.MINUTE_MS - 1,
               200, 2, 1, 100, 0]
        if change is not None:
            row = change(index, row)
        writer.writerow(row)
    value = io.BytesIO()
    with zipfile.ZipFile(value, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("wrong.csv" if wrong_member else spec.filename.removesuffix(".zip") + ".csv",
                         raw.getvalue().encode("utf-8"))
    return value.getvalue()


def fixture_url_map(specs, tick_value):
    out = {A.TICK_URL: tick_value}
    for spec in specs:
        value = zip_value(spec)
        out[spec.url] = value
        out[spec.url + ".CHECKSUM"] = f"{A.sha256(value)}  {spec.filename}\n".encode("ascii")
    return out


class ArchiveTest(unittest.TestCase):
    def setUp(self):
        self.daily = A.Piece("BTC", date(2026, 12, 1), date(2026, 12, 2))

    def test_exact_default_scope_and_named_paths(self):
        plan = A.make_plan(A.REFERENCE_END)
        self.assertEqual(len(plan), 400)
        self.assertEqual(len({p.local for p in plan}), 400)
        self.assertEqual({p.coin for p in plan}, set(A.COINS))
        self.assertEqual(sum(p.rows for p in plan), 1_411_200)
        self.assertEqual(plan[0].local, "minute/1000PEPEUSDT-1m-2026-11.zip")
        self.assertEqual(plan[-1].local, "minute_daily/XRPUSDT-1m-2026-12-19.zip")
        self.assertEqual(len(A.make_plan(A.MAX_END)), 640)
        with self.assertRaisesRegex(ValueError, "exclusive UTC"):
            A.make_plan(date(2026, 12, 19))

    def test_checksum_exact_name_and_one_record(self):
        name = self.daily.filename
        digest = "a" * 64
        self.assertEqual(A.sidecar_digest(f"{digest} *{name}\r\n".encode(), name), digest)
        for receipt in (f"{digest} wrong.zip", f"{digest} ../{name}", f"{digest} {name}\n{digest} {name}", f"00 {name}"):
            with self.assertRaisesRegex(ValueError, "checksum"):
                A.sidecar_digest(receipt.encode(), name)

    def test_gap_duplicate_last_bar_and_wrong_close_fail(self):
        def changed(field, value):
            def edit(i, row):
                if i == 2:
                    row[field] += value
                return row
            return edit
        for options in (
            {"skip": 2},
            {"change": changed(0, -A.MINUTE_MS)},
            {"change": changed(6, -1)},
        ):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, "non-contiguous"):
                A.validate_zip(zip_value(self.daily, **options), self.daily)
        with self.assertRaisesRegex(ValueError, "expected 1440 minutes"):
            A.validate_zip(zip_value(self.daily, skip=1439), self.daily)

    def test_ohlc_and_csv_member_fail(self):
        with self.assertRaisesRegex(ValueError, "matching archive name"):
            A.validate_zip(zip_value(self.daily, wrong_member=True), self.daily)
        def bad_high(i, row):
            if i == 1:
                row[2] = 1
            return row
        with self.assertRaisesRegex(ValueError, "invalid OHLCV"):
            A.validate_zip(zip_value(self.daily, change=bad_high), self.daily)
        A.validate_zip(zip_value(self.daily), self.daily)

    def test_mismatch_never_installs_or_replaces_zip(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            urlmap = fixture_url_map([self.daily], b"unused")
            urlmap[self.daily.url] += b"corruption"
            fetch = lambda url, limit: urlmap[url]
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                A.prepare_piece(root, self.daily, fetch)
            path = root / self.daily.local
            self.assertFalse(path.exists())
            self.assertFalse(path.with_name(path.name + ".CHECKSUM").exists())
            path.parent.mkdir(parents=True)
            path.write_bytes(b"existing conflicting input")
            with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                A.prepare_piece(root, self.daily, fetch)
            self.assertEqual(path.read_bytes(), b"existing conflicting input")

    def test_matching_checksum_does_not_mask_missing_bar(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = zip_value(self.daily, skip=7)
            sidecar = f"{A.sha256(bad)}  {self.daily.filename}\n".encode("ascii")
            fetch = lambda url, limit: sidecar if url.endswith(".CHECKSUM") else bad
            with self.assertRaisesRegex(ValueError, "non-contiguous"):
                A.prepare_piece(Path(folder), self.daily, fetch)
            self.assertFalse((Path(folder) / self.daily.local).exists())

    def test_missing_offline_file_never_calls_network(self):
        with tempfile.TemporaryDirectory() as folder:
            def forbidden(*args):
                self.fail("Offline check attempted a download")
            with self.assertRaisesRegex(ValueError, "Missing local input"):
                A.prepare_piece(Path(folder), self.daily, forbidden, verify_only=True)

    def test_refuse_extra_symbol_in_selector_wildcard(self):
        with tempfile.TemporaryDirectory() as folder:
            bad = Path(folder) / "minute_daily" / "NOTINFLEETUSDT-1m-2026-12-01.zip"
            bad.parent.mkdir()
            bad.touch()
            with self.assertRaisesRegex(ValueError, "Unexpected symbols"):
                A.run(folder, fetch=lambda *args: self.fail("Fetched before checking scope"))

    def test_cli_fixture_roundtrip_offline_and_manifest_lock(self):
        end = date(2026, 12, 2)
        ticks = b"symbol,rank,name,tick,sha256\nBTC,1,Bitcoin,0.01,fixture\n"
        with patch.multiple(A, COINS=("BTC",), REFERENCE_END=end, TICK_SHA256=A.sha256(ticks)):
            specs = A.make_plan(end)
            urlmap = fixture_url_map(specs, ticks)
            with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as fresh:
                with patch.object(A, "fetch_url", side_effect=lambda url, limit: urlmap[url]) as fetch:
                    with redirect_stdout(io.StringIO()):
                        A.main(["--archive", folder, "--evaluation-end", end.isoformat(), "--workers", "1"])
                    self.assertEqual({c.args[0] for c in fetch.call_args_list}, set(urlmap))
                manifest = Path(folder) / f"fleet65_archive_manifest_{end.isoformat()}.json"
                frozen = manifest.read_bytes()
                x = json.loads(frozen)
                self.assertEqual((x["files"], x["rows"]), (2, 44_640))
                with patch.object(A, "fetch_url", side_effect=AssertionError("network")) as fetch:
                    with patch.object(A, "install_file", side_effect=AssertionError("write")):
                        with redirect_stdout(io.StringIO()):
                            A.main(["--archive", folder, "--evaluation-end", end.isoformat(), "--verify-only"])
                        fetch.assert_not_called()
                result = A.run(fresh, end, workers=1, lock_path=manifest, fetch=lambda url, limit: urlmap[url])
                self.assertEqual(result, x)
                self.assertEqual((Path(fresh) / manifest.name).read_bytes(), frozen)
            with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as fresh:
                A.run(folder, end, workers=1, fetch=lambda url, limit: urlmap[url])
                manifest = Path(folder) / f"fleet65_archive_manifest_{end.isoformat()}.json"
                moon = specs[0]
                urlmap[moon.url + ".CHECKSUM"] = f"{'b' * 64}  {moon.filename}\n".encode()
                with self.assertRaisesRegex(ValueError, "checksum differs from the pinned manifest"):
                    A.run(fresh, end, workers=1, lock_path=manifest, fetch=lambda url, limit: urlmap[url])
                self.assertFalse((Path(fresh) / manifest.name).exists())


if __name__ == "__main__":
    unittest.main()
