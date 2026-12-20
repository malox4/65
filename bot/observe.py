"""Evaluate frozen paper signal filters from public closed Binance spot candles.

This is an equal-risk signal study, not the paper portfolio or a Pine backtest.
No credentials, orders, or writes to the paper database.
"""
import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from random import Random
import statistics
import time
from urllib.parse import urlencode
from urllib.request import urlopen

from bot.execution import ENTRY_STEP, FEE, MARKET, MODEL_ID, SLIPPAGE, entry_quote, exit_on_bar, unit_pnl
from bot.history import INTERVALS, KLINES, PAIRS
from bot.observe_archive import load_spot, normalize_symbol
from bot.research.indicators import Series
from bot.research.patterns import Market, detect
from bot.signal_quality import confirmed, signal_key
from bot.strategy import ENTRY_RANK, HOLD_HOURS, TARGET_R, check

SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT", "SOLUSDT")
INTERVALS_USED = ("15m", "1h", "4h")
STEPS = {**INTERVALS, "1m": ENTRY_STEP}
SECONDS_PER_DAY = 86400
WARMUP_DAYS = 40
MAX_API_DAYS = 14
MAX_ARCHIVE_DAYS = 56
MAX_API_SYMBOLS = 5
MAX_ARCHIVE_SYMBOLS = 50
CONTEXT = (("BTCUSDT", "15m"), ("BTCUSDT", "1h"))
BOOTSTRAP_DRAWS = 2000
BOOTSTRAP_SEED = 65
MIN_CI_TRADES = 30
MIN_CI_DAYS = 10
VARIANTS = ("baseline", "confirmed_v2")


def stamp(text):
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("time must include a UTC offset")
    return int(value.timestamp())


def utc(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


def public_series(symbol, interval, start, end):
    step = STEPS[interval]
    cursor = start // step * step
    result = []
    while cursor + step <= end:
        params = urlencode({
            "symbol": symbol, "interval": interval, "startTime": cursor * 1000,
            "endTime": end * 1000 - 1, "limit": 1000,
        })
        for attempt in range(3):
            try:
                with urlopen(f"{KLINES}?{params}", timeout=20) as response:
                    page = json.load(response)
                if not isinstance(page, list):
                    raise ValueError("invalid candle response")
                break
            except (OSError, ValueError):
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
        if not page:
            break
        for row in page:
            opened = int(row[0]) // 1000
            if opened + step <= end:
                result.append((opened, *map(float, (row[1], row[2], row[3], row[4], row[5], row[7]))))
        next_cursor = int(page[-1][0]) // 1000 + step
        if next_cursor <= cursor:
            raise ValueError("candle pagination did not advance")
        cursor = next_cursor
        if len(page) < 1000:
            break
    first_time = start // step * step
    last_exclusive = end // step * step
    if (not result or len(result) != (last_exclusive - first_time) // step or
            result[0][0] != first_time or result[-1][0] != last_exclusive - step):
        raise ValueError(f"incomplete {symbol} {interval} history ({len(result)} candles)")
    if any(current[0] - previous[0] != step for previous, current in zip(result, result[1:])):
        raise ValueError(f"gap in {symbol} {interval} history")
    return Series(result, step)


def outcome(series, start, side, fill, stop, target, unit_risk, *, as_of=None):
    """Score *post-entry* execution minutes only; never look past the cut-off."""
    if series.step != ENTRY_STEP:
        raise ValueError("needs closed 1m execution candles")
    limit = HOLD_HOURS * 3600 // ENTRY_STEP
    if start >= len(series):
        return "open", None, None
    expected = int(series.time[start])
    for i in range(start, min(len(series), start + limit)):
        opened = int(series.time[i])
        if as_of is not None and opened + ENTRY_STEP > as_of:
            break
        if opened != expected:
            raise ValueError("gap in 1m execution history")
        expected += ENTRY_STEP
        result = exit_on_bar(side, stop, target, series.open[i], series.high[i],
                             series.low[i], series.close[i], timed=(i == start + limit - 1))
        if result is not None:
            status, price = result
            return status, float(unit_pnl(side, fill, price) / unit_risk), expected
    return "open", None, None


def simulate(series, signals, start, end, strict):
    """Apply signal decisions to an independently supplied closed 1m spot series."""
    if series.step != ENTRY_STEP:
        raise ValueError("needs closed 1m execution candles")
    selected = []
    seen = set()
    busy_until = start - 1
    for signal in sorted(signals, key=lambda s: (s["entry_time"], s["pattern"], s["side"])):
        when = signal["entry_time"]
        if not start <= when < end:
            continue
        if strict:
            if not confirmed(signal):
                continue
        elif check(signal["pattern"], signal["h1"], signal["h4"], signal["btc_h1"],
                   signal["atr_rank"], "", ENTRY_RANK):
            continue
        key = signal_key(signal["symbol"], signal["pattern"], signal["side"], when)
        if key in seen or when < busy_until:
            continue
        seen.add(key)
        i = series.index.get(when)
        if i is None or when + ENTRY_STEP > end:
            continue  # never substitute a late candle or trade beyond the cutoff
        side, stop = signal["side"], signal["stop"]
        target = signal["entry"] + side * TARGET_R * signal["risk"]
        plan = entry_quote(when, int(series.time[i]), float(series.close[i]), when + ENTRY_STEP,
                           side, stop, target, strict=strict)
        if plan is None:
            continue
        fill, unit_risk, _ = plan
        if i + 1 < len(series) and int(series.time[i + 1]) != when + ENTRY_STEP:
            raise ValueError("missing first post-entry minute")
        status, r, closed = outcome(series, i + 1, side, fill, stop, target, unit_risk, as_of=end)
        busy_until = closed if closed is not None else math.inf
        selected.append({"key": key, "symbol": signal["symbol"], "at": when,
                         "filled_at": when + ENTRY_STEP, "fill": fill,
                         "pattern": signal["pattern"], "status": status, "r": r, "closed": closed})
    return selected


def _quantile(ordered, p):
    at = (len(ordered) - 1) * p
    i = int(at)
    return ordered[i] + (at - i) * (ordered[min(i + 1, len(ordered) - 1)] - ordered[i])


def mean_r_interval(completed):
    """Exploratory percentile CI, resampling whole UTC exit days across symbols."""
    by_day = defaultdict(list)
    for trade in completed:
        by_day[int(trade["closed"]) // SECONDS_PER_DAY].append(trade["r"])
    result = {"method": "UTC exit-day cluster percentile bootstrap", "level": 0.95,
              "draws": BOOTSTRAP_DRAWS, "seed": BOOTSTRAP_SEED,
              "resolved_trades": len(completed), "utc_exit_days": len(by_day),
              "min_resolved_trades": MIN_CI_TRADES, "min_utc_exit_days": MIN_CI_DAYS,
              "status": "insufficient_sample", "low": None, "high": None}
    if len(completed) < MIN_CI_TRADES or len(by_day) < MIN_CI_DAYS:
        return result
    # Resample active exit-day clusters, carrying all same-day trades together.
    # The estimand is mean R per trade (not the mean of daily means).
    clusters = [(sum(by_day[day]), len(by_day[day])) for day in sorted(by_day)]
    rng = Random(BOOTSTRAP_SEED)
    estimates = []
    for _ in range(BOOTSTRAP_DRAWS):
        sample_total = count = 0
        for total, n in rng.choices(clusters, k=len(clusters)):
            sample_total += total
            count += n
        estimates.append(sample_total / count)
    estimates.sort()
    return {**result, "status": "estimated",
            "low": round(_quantile(estimates, 0.025), 4),
            "high": round(_quantile(estimates, 0.975), 4)}


def summary(trades):
    completed = sorted((t for t in trades if t["r"] is not None), key=lambda t: (t["closed"], t["key"]))
    values = [t["r"] for t in completed]
    net = sum(values)
    balance = peak = drawdown = 0.0
    for value in values:
        balance += value
        peak = max(peak, balance)
        drawdown = max(drawdown, peak - balance)
    losses = -sum(v for v in values if v < 0)
    wins = sum(v > 0 for v in values)
    return {"signals": len(trades), "closed": len(values), "open": len(trades) - len(values),
            "wins": wins, "win_rate_pct": round(100 * wins / len(values), 2) if values else None,
            "net_r": round(net, 3) if values else None,
            "mean_r": round(statistics.mean(values), 3) if values else None,
            "mean_r_ci95": mean_r_interval(completed),
            "max_drawdown_r": round(drawdown, 3) if values else None,
            "profit_factor": round(sum(v for v in values if v > 0) / losses, 3) if losses else None}


def _public_data(symbols, start, first, end):
    jobs = list(dict.fromkeys((*CONTEXT,
                             *((symbol, interval) for symbol in symbols for interval in (*INTERVALS_USED, "1m")))))
    data, errors = {}, {}
    with ThreadPoolExecutor(max_workers=6) as workers:
        futures = {job: workers.submit(public_series, *job, start if job[1] == "1m" else first, end) for job in jobs}
        for (symbol, interval), future in futures.items():
            try:
                data[symbol, interval] = future.result()
            except (OSError, ValueError, IndexError, KeyError, TypeError) as exc:
                errors[f"{symbol}/{interval}"] = str(exc)
    return data, errors


def _collect_symbol(symbol, series, btc, start, end):
    market = Market(symbol, series["15m"], series["1h"], series["4h"], *btc)
    signals = [dict(s, symbol=symbol) for s in detect(market)]
    return {kind: simulate(series["1m"], signals, start, end, strict=(kind == "confirmed_v2"))
            for kind in VARIANTS}


def _archive_data(root, symbol, start, first, end, intervals, manifest):
    windows = {interval: (STEPS[interval], start if interval == "1m" else first) for interval in intervals}
    data, inputs = load_spot(root, symbol, windows, end)
    manifest[symbol] = inputs
    return data


def _selected_symbols(values):
    symbols = tuple(dict.fromkeys(normalize_symbol(value) for value in values))
    if not symbols:
        raise ValueError("at least one symbol is required")
    return symbols


def _check_window(start, end, symbols, archive_dir):
    days = MAX_ARCHIVE_DAYS if archive_dir is not None else MAX_API_DAYS
    limit = MAX_ARCHIVE_SYMBOLS if archive_dir is not None else MAX_API_SYMBOLS
    if start % STEPS["15m"] or end % STEPS["15m"] or end <= start:
        raise ValueError("use aligned 15-minute boundaries and a positive window")
    if end - start > days * SECONDS_PER_DAY or len(symbols) > limit:
        if archive_dir is None:
            raise ValueError(f"live API is capped at {MAX_API_SYMBOLS} symbols and {MAX_API_DAYS} days; "
                             "use --archive-dir with local Binance Vision Spot 1m ZIPs")
        raise ValueError(f"archive mode accepts at most {MAX_ARCHIVE_SYMBOLS} symbols and {MAX_ARCHIVE_DAYS} days")


def run(start, end, symbols=SYMBOLS, *, archive_dir=None):
    symbols = _selected_symbols(symbols)
    _check_window(start, end, symbols, archive_dir)
    requested_end = end
    end = min(end, int(time.time())) // STEPS["15m"] * STEPS["15m"]
    report = {"start": utc(start), "as_of": utc(end), "end": utc(requested_end),
              "period_complete": end == requested_end,
              "requested_symbols": list(symbols), "symbols": [], "excluded_symbols": {},
              "errors": {}, "by_symbol": {},
              "market": MARKET, "execution_model": MODEL_ID,
              "source": "Binance Vision Spot 1m archives" if archive_dir is not None else "Binance public Spot API",
              "signal_warmup_days": WARMUP_DAYS, "btc_context_included": False,
              "execution_assumptions": "closed spot 1m, synthetic longs/shorts; no funding, liquidation or order-book fills",
              "analysis_assumptions": "one modeled position per symbol, equal-risk R; scanner timing not modeled; "
                                      "no historical universe reconstruction; interval is exploratory, "
                                      "resamples active UTC exit days, not independent coins",
              "fee_per_side": FEE, "slippage_per_side": SLIPPAGE}
    if end <= start:
        return {**report, "status": "waiting"}
    first = start - WARMUP_DAYS * SECONDS_PER_DAY
    errors, manifest = report["errors"], {}
    totals = {kind: [] for kind in VARIANTS}
    all_intervals = (*INTERVALS_USED, "1m")
    if archive_dir is None:
        data, failures = _public_data(symbols, start, first, end)
        errors.update(failures)
        btc = tuple(data.get(job) for job in CONTEXT)

        def load_symbol(symbol):
            return {frame: data[symbol, frame] for frame in all_intervals}
    else:
        report["archive_manifest"] = manifest
        # Stream one market at a time. Keep only BTC's higher-frame context in memory.
        btc_full = None
        try:
            frames = all_intervals if "BTCUSDT" in symbols else ("15m", "1h")
            btc_full = _archive_data(archive_dir, "BTCUSDT", start, first, end, frames, manifest)
        except (OSError, ValueError, IndexError, OverflowError) as exc:
            errors["BTCUSDT/archive"] = str(exc)
        btc = ((btc_full["15m"], btc_full["1h"]) if btc_full is not None else (None, None))

        def load_symbol(symbol):
            if symbol == "BTCUSDT":
                return btc_full
            return _archive_data(archive_dir, symbol, start, first, end, all_intervals, manifest)

    report["btc_context_included"] = all(series is not None for series in btc)
    for symbol in symbols:
        if not report["btc_context_included"]:
            report["excluded_symbols"][symbol] = "BTCUSDT 15m/1h context is unavailable"
            continue
        try:
            trades = _collect_symbol(symbol, load_symbol(symbol), btc, start, end)
        except KeyError as exc:
            errors.setdefault(f"{symbol}/replay", f"missing input {exc}")
            report["excluded_symbols"][symbol] = "incomplete or invalid inputs"
            continue
        except (OSError, ValueError, IndexError, OverflowError) as exc:
            errors[f"{symbol}/replay"] = str(exc)
            report["excluded_symbols"][symbol] = "incomplete or invalid inputs"
            continue
        report["symbols"].append(symbol)
        report["by_symbol"][symbol] = {kind: summary(trades[kind]) for kind in VARIANTS}
        for kind in VARIANTS:
            totals[kind].extend(trades[kind])
    coverage = {"requested": len(symbols), "included": len(report["symbols"]),
                "excluded": len(report["excluded_symbols"])}
    status = "ok" if not coverage["excluded"] and report["period_complete"] else "incomplete"
    return {**report, "status": status, "coverage": coverage,
            **{kind: summary(totals[kind]) for kind in VARIANTS}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, help="inclusive UTC-aligned 15m timestamp with offset")
    parser.add_argument("--end", required=True, help="exclusive UTC-aligned 15m timestamp with offset")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--universe", choices=("default", "scanner"), default="default",
                       help="default five pairs, or up to 50 pairs from the current scanner")
    group.add_argument("--symbols", nargs="+", metavar="SYMBOL",
                       help="explicit Spot USDT pairs, separated by spaces and/or commas")
    parser.add_argument("--archive-dir", type=Path,
                        help="flat local Binance Vision Spot 1m ZIPs and provider checksums; enables up to 56 days")
    args = parser.parse_args()
    try:
        start, end = stamp(args.start), stamp(args.end)
        symbols = (_selected_symbols(symbol for value in args.symbols for symbol in value.split(","))
                   if args.symbols is not None else (PAIRS if args.universe == "scanner" else SYMBOLS))
        if args.archive_dir is not None and not args.archive_dir.is_dir():
            raise ValueError("--archive-dir must be an existing directory")
        result = run(start, end, symbols, archive_dir=args.archive_dir)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
