"""Fetch and verify the frozen Fleet20 USD-M 1m dataset for paper research."""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import tempfile
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date, datetime, time as walltime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, build_opener

SOURCE = "https://data.binance.vision/data/futures/um"
COINS = tuple("1000PEPE AAVE ADA ASTER ATOM AVAX BNB BTC DOGE ETC ETH HBAR ICP LINK LTC SOL TRX WLFI XLM XRP".split())
NOVEMBER = date(2026, 11, 1)
DECEMBER = date(2026, 12, 1)
REFERENCE_END = date(2026, 12, 20)
MAX_END = date(2027, 1, 1)
DAY = timedelta(days=1)
MINUTE_MS = 60_000
TICK_COMMIT = "39a5d2538e1c8054d8953ed10b3f642c57a05bed"
TICK_PATH = "orbit/universe100.csv"
TICK_URL = f"https://raw.githubusercontent.com/malox4/65/{TICK_COMMIT}/{TICK_PATH}"
TICK_SHA256 = "7134031651cac7aa14513cff3ff7453443d014c397a7ac08b2a9600ea1bec3f1"
# Reproduce the original research convention; this is NOT exchange tick metadata.
TICK_FALLBACK = {"1000PEPE": 1e-8}
HEADER = tuple("open_time open high low close volume close_time quote_volume count taker_buy_volume taker_buy_quote_volume ignore".split())
ZIP_LIMIT = 16 * 1024 * 1024
CSV_LIMIT = 32 * 1024 * 1024
TICK_LIMIT = 64 * 1024
CHECKSUM_LIMIT = 1024
HEX = re.compile(r"[0-9a-f]{64}")


def utc_ms(day):
    return int(datetime.combine(day, walltime(), tzinfo=timezone.utc).timestamp()) * 1000


@dataclass(frozen=True)
class Piece:
    coin: str
    start: date
    end: date
    monthly: bool = False

    @property
    def filename(self):
        stamp = self.start.isoformat()[:7] if self.monthly else self.start.isoformat()
        return f"{self.coin}USDT-1m-{stamp}.zip"

    @property
    def local(self):
        return ("minute/" if self.monthly else "minute_daily/") + self.filename

    @property
    def url(self):
        frequency = "monthly" if self.monthly else "daily"
        return f"{SOURCE}/{frequency}/klines/{self.coin}USDT/1m/{self.filename}"

    @property
    def rows(self):
        return (self.end - self.start).days * 1440


def make_plan(end):
    if not REFERENCE_END <= end <= MAX_END:
        raise ValueError(f"Use an exclusive UTC date from {REFERENCE_END} to {MAX_END}")
    days = [DECEMBER + i * DAY for i in range((end - DECEMBER).days)]
    return tuple(
        spec
        for coin in COINS
        for spec in (
            Piece(coin, NOVEMBER, DECEMBER, monthly=True),
            *(Piece(coin, day, day + DAY) for day in days),
        )
    )


def sha256(value):
    return hashlib.sha256(value).hexdigest()


def sidecar_digest(value, filename):
    try:
        line = value.decode("ascii").strip()
    except UnicodeDecodeError as exc:
        raise ValueError(f"{filename}: non-ASCII checksum") from exc
    match = re.fullmatch(r"([0-9a-fA-F]{64})[ \t]+\*?" + re.escape(filename), line)
    if match is None:
        raise ValueError(f"{filename}: invalid official checksum line or wrong filename")
    return match[1].lower()


def validate_zip(value, spec):
    """Exact timestamp grid, close boundaries and valid OHLCV, without extraction."""
    begin = utc_ms(spec.start)
    csv_name = spec.filename.removesuffix(".zip") + ".csv"
    try:
        with zipfile.ZipFile(io.BytesIO(value)) as archive:
            members = archive.infolist()
            if len(members) != 1 or members[0].filename != csv_name or members[0].file_size > CSV_LIMIT:
                raise ValueError("expected one bounded CSV with the matching archive name")
            with archive.open(members[0]) as binary, io.TextIOWrapper(binary, encoding="utf-8", newline="") as text:
                rows = csv.reader(text, strict=True)
                if tuple(next(rows, ())) != HEADER:
                    raise ValueError("unexpected USD-M kline header")
                count = 0
                for count, row in enumerate(rows, 1):
                    if len(row) != len(HEADER) or count > spec.rows:
                        raise ValueError(f"unexpected row size or extra bar at row {count}")
                    stamp = begin + (count - 1) * MINUTE_MS
                    if int(row[0]) != stamp or int(row[6]) != stamp + MINUTE_MS - 1:
                        raise ValueError(f"non-contiguous UTC minute or incorrect close at row {count}")
                    o, h, l, c, v, q, tv, tq = (float(row[i]) for i in (1, 2, 3, 4, 5, 7, 9, 10))
                    if (
                        not all(math.isfinite(x) for x in (o, h, l, c, v, q, tv, tq))
                        or min(o, h, l, c) <= 0 or min(v, q, tv, tq) < 0
                        or h < max(o, l, c) or l > min(o, h, c) or int(row[8]) < 0
                    ):
                        raise ValueError(f"invalid OHLCV at row {count}")
                if count != spec.rows:
                    raise ValueError(f"expected {spec.rows} minutes, found {count}")
    except (ValueError, OSError, csv.Error, RuntimeError, zipfile.BadZipFile) as exc:
        raise ValueError(f"{spec.filename}: {exc}") from exc


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def fetch_url(url, limit):
    """Read only the pinned public sources; no credentials or venue APIs."""
    for attempt in range(3):
        try:
            with build_opener(_NoRedirect()).open(url, timeout=25) as response:
                if response.geturl() != url:
                    raise ValueError(f"Unexpected redirect for {url}")
                return bounded_read(response, limit)
        except HTTPError as exc:
            if exc.code == 404:
                raise ValueError(f"Public file not published or unavailable: {url}") from exc
            if exc.code not in (408, 425, 429, 500, 502, 503, 504) or attempt == 2:
                raise ValueError(f"HTTP {exc.code} fetching {url}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            if attempt == 2:
                raise ValueError(f"Could not download {url}: {exc}") from exc
        time.sleep(2 ** attempt)
    raise AssertionError("unreachable retry state")


def bounded_read(stream, limit):
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Input exceeds expected file size limit")
    return data


def read_file(path, limit):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected a regular file: {path}")
    with path.open("rb") as handle:
        return bounded_read(handle, limit)


def read_or_fetch(path, url, limit, fetch, verify_only):
    if path.exists() or path.is_symlink():
        return read_file(path, limit), False
    if verify_only:
        raise ValueError(f"Missing local input for offline verification: {path}")
    data = fetch(url, limit)
    if len(data) > limit:
        raise ValueError(f"Downloaded input exceeds size limit: {url}")
    return data, True


def install_file(path, value):
    """Publish a fully checked file atomically, never replace an existing one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    tmp = Path(filename)
    try:
        with os.fdopen(fd, "wb") as output:
            output.write(value)
        try:
            os.link(tmp, path)
        except FileExistsError:
            if read_file(path, len(value)) != value:
                raise ValueError(f"Conflicting existing input: {path}")
    finally:
        tmp.unlink()


def prepare_piece(root, spec, fetch, verify_only=False, expected_digest=None):
    path = root / spec.local
    sidecar = path.with_name(path.name + ".CHECKSUM")
    checksum_url = spec.url + ".CHECKSUM"
    receipt, new_receipt = read_or_fetch(sidecar, checksum_url, CHECKSUM_LIMIT, fetch, verify_only)
    digest = sidecar_digest(receipt, spec.filename)
    if expected_digest is not None and expected_digest != digest:
        raise ValueError(f"{spec.filename}: official checksum differs from the pinned manifest")
    value, new_zip = read_or_fetch(path, spec.url, ZIP_LIMIT, fetch, verify_only)
    if sha256(value) != digest:
        raise ValueError(f"{spec.filename}: SHA-256 mismatch; refusing to use or replace archive")
    validate_zip(value, spec)
    if new_zip:
        install_file(path, value)
    if new_receipt:
        install_file(sidecar, receipt)
    return dict(path=spec.local, coin=spec.coin, url=spec.url, checksum_url=checksum_url,
                sha256=digest, size_bytes=len(value), rows=spec.rows,
                start_utc=spec.start.isoformat(), end_exclusive_utc=spec.end.isoformat())


def prepare_ticks(root, fetch, verify_only):
    path = root / TICK_PATH
    value, new = read_or_fetch(path, TICK_URL, TICK_LIMIT, fetch, verify_only)
    if sha256(value) != TICK_SHA256:
        raise ValueError("universe100.csv differs from the pinned original tick file")
    with io.StringIO(value.decode("utf-8"), newline="") as handle:
        table = list(csv.DictReader(handle))
    symbols = {r["symbol"]: float(r["tick"]) for r in table}
    if (
        len(symbols) != len(table)
        or set(COINS) - set(symbols) != set(COINS).intersection(TICK_FALLBACK)
        or not all(math.isfinite(n) and n > 0 for n in symbols.values())
    ):
        raise ValueError("universe100.csv does not match original tick coverage")
    if new:
        install_file(path, value)
    return dict(path=TICK_PATH, url=TICK_URL, commit=TICK_COMMIT, sha256=TICK_SHA256,
                research_fallback={s: n for s, n in TICK_FALLBACK.items() if s in COINS})


def lock_digests(lock, specs, end):
    """Reject wrong scopes or digests *before* installing any candle file."""
    try:
        rows = lock["archives"]
        digests = {row["path"]: row["sha256"] for row in rows}
        if (
            lock["version"] != 1 or lock["market"] != "Binance USD-M futures"
            or lock["interval"] != "1m" or lock["end_exclusive_utc"] != end.isoformat()
            or lock["coins"] != list(COINS) or lock["ticks"]["sha256"] != TICK_SHA256
            or len(digests) != len(rows) or set(digests) != {s.local for s in specs}
            or not all(isinstance(x, str) and HEX.fullmatch(x) for x in digests.values())
        ):
            raise ValueError("invalid manifest scope or digests")
        return digests
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Input manifest is not an exact Fleet20 archive lock: {exc}") from exc


def run(root, end=REFERENCE_END, *, workers=8, verify_only=False, lock_path=None, fetch=None):
    """Build or verify the exact layout consumed by selector65_prune."""
    if not 1 <= workers <= 16:
        raise ValueError("Use 1–16 workers")
    root = Path(root)
    fetch = fetch_url if fetch is None else fetch
    specs = make_plan(end)
    manifest_path = root / f"fleet65_archive_manifest_{end.isoformat()}.json"
    locks = []
    if manifest_path.exists() or manifest_path.is_symlink():
        locks.append(json.loads(read_file(manifest_path, CSV_LIMIT)))
    if lock_path is not None:
        locks.append(json.loads(read_file(Path(lock_path), CSV_LIMIT)))
    digests = lock_digests(locks[0], specs, end) if locks else {}
    for doc in locks[1:]:
        lock_digests(doc, specs, end)
        if doc != locks[0]:
            raise ValueError("Existing and requested manifests differ")
    # Existing readers infer the entire universe from this particular wildcard.
    # Refuse an archive that would silently alter the comparator's roster.
    expected_dec1 = {f"{s}USDT-1m-2026-12-01.zip" for s in COINS}
    extra = {p.name for p in (root / "minute_daily").glob("*-2026-12-01.zip")} - expected_dec1
    if extra:
        raise ValueError(f"Unexpected symbols in frozen Fleet20 archive: {', '.join(sorted(extra))}")
    ticks = prepare_ticks(root, fetch, verify_only)
    records = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {pool.submit(prepare_piece, root, p, fetch, verify_only, digests.get(p.local)): p for p in specs}
        try:
            for finished in as_completed(pending):
                spec = pending[finished]
                records[spec.local] = finished.result()
        except BaseException:
            for f in pending:
                f.cancel()
            raise
    actual_dec1 = {p.name for p in (root / "minute_daily").glob("*-2026-12-01.zip")}
    if actual_dec1 != expected_dec1:
        raise ValueError("Incomplete or non-frozen December universe")
    manifest = dict(version=1, market="Binance USD-M futures", interval="1m", coins=list(COINS),
                    start_utc=NOVEMBER.isoformat(), end_exclusive_utc=end.isoformat(), ticks=ticks,
                    files=len(records), rows=sum(r["rows"] for r in records.values()),
                    archives=[records[p.local] for p in specs])
    if manifest["rows"] != len(COINS) * (end - NOVEMBER).days * 1440:
        raise ValueError("Incomplete contiguous coverage")
    if locks and manifest != locks[0]:
        raise ValueError("Verified data metadata differs from the pinned manifest")
    if not verify_only and not manifest_path.exists():
        install_file(manifest_path, (json.dumps(manifest, indent=2, allow_nan=False) + "\n").encode("utf-8"))
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, help="private local archive directory")
    parser.add_argument("--evaluation-end", default=REFERENCE_END, type=date.fromisoformat,
                        help="exclusive UTC YYYY-MM-DD, aligned to selector65_prune")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--verify-only", action="store_true", help="offline check; never writes or downloads")
    parser.add_argument("--lock", help="previous manifest to reproduce byte-for-byte")
    args = parser.parse_args(argv)
    try:
        manifest = run(args.archive, args.evaluation_end, workers=args.workers,
                       verify_only=args.verify_only, lock_path=args.lock)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"fleet65-archive: {exc}\n")
    print(json.dumps({k: v for k, v in manifest.items() if k not in ("archives", "ticks")}, indent=2))


if __name__ == "__main__":
    main()
