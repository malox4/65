"""Evaluate frozen paper signal filters from public closed Binance spot candles.

This is an equal-risk signal study, not the paper portfolio or a Pine backtest.
No credentials, orders, or writes to the paper database.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import math
import statistics
import time
from urllib.parse import urlencode
from urllib.request import urlopen

from bot.history import INTERVALS, KLINES
from bot.research.indicators import Series
from bot.research.patterns import Market, detect
from bot.signal_quality import FEE, SLIPPAGE, confirmed, quote, signal_key
from bot.strategy import ENTRY_RANK, HOLD_HOURS, TARGET_R, check

SYMBOLS = ("BTCUSDT", "ETHUSDT", "BNBUSDT", "XRPUSDT", "SOLUSDT")
INTERVALS_USED = ("15m", "1h", "4h")
SECONDS_PER_DAY = 86400


def stamp(text):
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("time must include a UTC offset")
    return int(value.timestamp())


def utc(value):
    return datetime.fromtimestamp(value, timezone.utc).isoformat()


def public_series(symbol, interval, start, end):
    step = INTERVALS[interval]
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
    expected = end // step
    if len(result) < (end - start) // step - 1 or not result or result[-1][0] != (expected - 1) * step:
        raise ValueError(f"incomplete {symbol} {interval} history ({len(result)} candles)")
    if any(current[0] - previous[0] != step for previous, current in zip(result, result[1:])):
        raise ValueError(f"gap in {symbol} {interval} history")
    return Series(result, step)


def outcome(series, start, side, fill, stop, target, unit_risk):
    limit = HOLD_HOURS * 4
    for i in range(start, min(len(series), start + limit)):
        if side * (series.low[i] - stop if side == 1 else series.high[i] - stop) <= 0:
            exit_price = min(series.open[i], stop) if side == 1 else max(series.open[i], stop)
            status = "stop"
        elif side * (series.high[i] - target if side == 1 else series.low[i] - target) >= 0:
            exit_price, status = target, "target"
        elif i == start + limit - 1:
            exit_price, status = series.close[i], "time"
        else:
            continue
        price = exit_price * (1 - side * SLIPPAGE)
        pnl = side * (price - fill) - FEE * (fill + price)
        return status, float(pnl / unit_risk), int(series.time[i]) + series.step
    return "open", None, None


def simulate(series, signals, start, end, strict):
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
        if i is None:
            continue  # next candle has not closed yet, or is after the observation cutoff
        side, stop = signal["side"], signal["stop"]
        target = signal["entry"] + side * TARGET_R * signal["risk"]
        plan = quote(side, float(series.open[i]), stop, target, strict=strict)
        if plan is None:
            continue
        fill, unit_risk, _ = plan
        status, r, closed = outcome(series, i, side, fill, stop, target, unit_risk)
        busy_until = closed if closed is not None else math.inf
        selected.append({"key": key, "symbol": signal["symbol"], "at": when,
                         "pattern": signal["pattern"], "status": status, "r": r, "closed": closed})
    return selected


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
    return {"signals": len(trades), "closed": len(values), "open": len(trades) - len(values),
            "wins": sum(v > 0 for v in values), "net_r": round(net, 3) if values else None,
            "mean_r": round(statistics.mean(values), 3) if values else None,
            "max_drawdown_r": round(drawdown, 3) if values else None,
            "profit_factor": round(sum(v for v in values if v > 0) / losses, 3) if losses else None}


def run(start, end):
    requested_end = end
    end = min(end, int(time.time())) // 900 * 900
    if end <= start:
        return {"start": utc(start), "as_of": utc(end), "end": utc(requested_end), "status": "waiting"}
    first = start - 40 * SECONDS_PER_DAY
    jobs = [(symbol, interval) for symbol in SYMBOLS for interval in INTERVALS_USED]
    data, errors = {}, {}
    with ThreadPoolExecutor(max_workers=6) as workers:
        futures = {job: workers.submit(public_series, *job, first, end) for job in jobs}
        for (symbol, interval), future in futures.items():
            try:
                data[symbol, interval] = future.result()
            except (OSError, ValueError, IndexError) as exc:
                errors[f"{symbol}/{interval}"] = str(exc)
    baseline, improved, included = [], [], []
    if ("BTCUSDT", "15m") in data and ("BTCUSDT", "1h") in data:
        for symbol in SYMBOLS:
            if any((symbol, interval) not in data for interval in INTERVALS_USED):
                continue
            s15, s1h, s4h = (data[symbol, interval] for interval in INTERVALS_USED)
            market = Market(symbol, s15, s1h, s4h, data["BTCUSDT", "15m"], data["BTCUSDT", "1h"])
            signals = [dict(s, symbol=symbol) for s in detect(market)]
            baseline.extend(simulate(s15, signals, start, end, False))
            improved.extend(simulate(s15, signals, start, end, True))
            included.append(symbol)
    return {"start": utc(start), "as_of": utc(end), "end": utc(requested_end),
            "status": "ok" if len(included) == len(SYMBOLS) else "incomplete",
            "symbols": included, "errors": errors, "baseline": summary(baseline), "confirmed_v2": summary(improved),
            "fee_per_side": FEE, "slippage_per_side": SLIPPAGE}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    args = parser.parse_args()
    start, end = stamp(args.start), stamp(args.end)
    if start % 900 or end % 900 or not 0 < end - start <= 14 * SECONDS_PER_DAY:
        parser.error("use 15-minute boundaries and a positive window of at most 14 days")
    print(json.dumps(run(start, end), indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
