"""Offline, checksum-verified Binance Vision Spot archives for paper observation."""
from calendar import monthrange
from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
import re
import zipfile

import numpy as np
import pandas as pd

from bot.execution import ENTRY_STEP, MARKET
from bot.research.indicators import Series

SOURCE = "https://data.binance.vision/data/spot"
_PAIR = re.compile(r"[A-Z0-9]{1,24}USDT")


def normalize_symbol(raw):
    symbol = raw.strip().upper()
    if not _PAIR.fullmatch(symbol):
        raise ValueError(f"expected a Binance Spot USDT symbol, got {raw!r}")
    return symbol


def _day(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).date()


def _utc_start(day):
    return int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp())


def _parts(root, symbol, start, end):
    """Prefer a cached monthly file, otherwise require each needed daily file."""
    date = _day(start)
    last = _day(end - 1)
    rows = []
    while date <= last:
        month_start = date.replace(day=1)
        next_month = month_start + timedelta(days=monthrange(date.year, date.month)[1])
        month = f"{date:%Y-%m}"
        if (root / f"{symbol}-1m-{month}.zip").exists():
            rows.append(("monthly", month, month_start, next_month))
            date = next_month
        else:
            next_day = date + timedelta(days=1)
            rows.append(("daily", date.isoformat(), date, next_day))
            date = next_day
    return rows


def _read(root, symbol, part, date, start, end):
    name = f"{symbol}-1m-{date}.zip"
    path = root / name
    checksum = path.with_name(f"{name}.CHECKSUM")
    if not path.is_file():
        raise ValueError(f"missing archive {name}")
    if not checksum.is_file():
        raise ValueError(f"missing checksum {checksum.name}")
    fields = checksum.read_text(encoding="ascii").split(maxsplit=1)
    if (not fields or not re.fullmatch(r"[0-9A-Fa-f]{64}", fields[0]) or
            (len(fields) > 1 and fields[1].strip().lstrip("*") != name)):
        raise ValueError(f"invalid checksum file {checksum.name}")
    sha = fields[0].lower()
    expected = (_utc_start(end) - _utc_start(start)) // ENTRY_STEP
    try:
        with path.open("rb") as archive:
            digest = hashlib.sha256()
            for block in iter(lambda: archive.read(1 << 20), b""):
                digest.update(block)
            if digest.hexdigest() != sha:
                raise ValueError(f"SHA-256 mismatch for {name}")
            archive.seek(0)
            with zipfile.ZipFile(archive) as container:
                files = [item for item in container.infolist() if not item.is_dir()]
                if (len(files) != 1 or files[0].filename != f"{path.stem}.csv" or
                        files[0].file_size > expected * 1024):
                    raise ValueError(f"unexpected CSV layout in {name}")
                with container.open(files[0]) as stream:
                    data = pd.read_csv(stream, header=None, usecols=(0, 1, 2, 3, 4, 5, 6, 7),
                                       dtype={0: np.int64, 6: np.int64}, nrows=expected + 1)
    except (OSError, RuntimeError, zipfile.BadZipFile) as error:
        raise ValueError(f"cannot read {name}: {error}") from error

    # Binance Spot archives may store milliseconds or microseconds; stay in ints.
    opened = data[0].to_numpy()
    closed = data[6].to_numpy()
    scale = np.where(opened >= 10**15, 10**6, 10**3)
    seconds = opened // scale
    wanted = np.arange(_utc_start(start), _utc_start(end), ENTRY_STEP, dtype=np.int64)
    if (not np.array_equal(seconds, wanted) or (opened % scale != 0).any() or
            not np.array_equal(closed, opened + ENTRY_STEP * scale - 1)):
        raise ValueError(f"missing, duplicated or invalid minute in {name}")
    values = data[[1, 2, 3, 4, 5, 7]].to_numpy(dtype=np.float64)
    o, h, l, c, v, q = values.T
    if (not np.isfinite(values).all() or (l <= 0).any() or (v < 0).any() or (q < 0).any() or
            (l > np.minimum(o, c)).any() or (h < np.maximum(o, c)).any()):
        raise ValueError(f"invalid OHLCV values in {name}")
    record = {"file": name, "sha256": sha, "provider_path": f"{SOURCE}/{part}/klines/{symbol}/1m/{name}"}
    return values, record


def load_spot(root, symbol, windows, end):
    """Build closed Series per interval from matching Binance Vision Spot ZIPs.

    windows maps interval -> (seconds per candle, requested start timestamp).
    Archives are never downloaded by this function. One missing, overlapping, or
    corrupt part excludes the stream instead of forward-filling market data.
    """
    if MARKET != "spot":
        raise ValueError("Binance Vision Spot input requires a spot execution model")
    root = Path(root)
    symbol = normalize_symbol(symbol)
    if not root.is_dir():
        raise ValueError("archive directory not found")
    floor = min(start // step * step for step, start in windows.values())
    planned = _parts(root, symbol, floor, end)
    missing = [f"{symbol}-1m-{date}.zip" for _, date, _, _ in planned
               if not (root / f"{symbol}-1m-{date}.zip").is_file()]
    if missing:
        more = f" and {len(missing) - 3} more" if len(missing) > 3 else ""
        raise ValueError(f"missing {len(missing)} archive part(s): {', '.join(missing[:3])}{more}")
    blocks, manifest = [], []
    for part, date, beginning, ending in planned:
        values, record = _read(root, symbol, part, date, beginning, ending)
        i = (max(floor, _utc_start(beginning)) - _utc_start(beginning)) // ENTRY_STEP
        j = (min(end, _utc_start(ending)) - _utc_start(beginning)) // ENTRY_STEP
        blocks.append(values[i:j])
        manifest.append(record)
    rows = np.concatenate(blocks)
    if len(rows) != (end - floor) // ENTRY_STEP:
        raise ValueError(f"unexpected minute coverage for {symbol}")
    result = {}
    for interval, (step, start) in windows.items():
        aligned_start = start // step * step
        aligned_end = end // step * step
        begin = (aligned_start - floor) // ENTRY_STEP
        cut = (aligned_end - floor) // ENTRY_STEP
        width = step // ENTRY_STEP
        cells = rows[begin:cut].reshape(-1, width, 6)
        if not len(cells):
            raise ValueError(f"no closed {interval} bars for {symbol}")
        result[interval] = Series(list(zip(
            range(aligned_start, aligned_end, step),
            cells[:, 0, 0], cells[:, :, 1].max(axis=1), cells[:, :, 2].min(axis=1),
            cells[:, -1, 3], cells[:, :, 4].sum(axis=1), cells[:, :, 5].sum(axis=1),
        )), step)
    return result, manifest
