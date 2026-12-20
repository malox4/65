"""Deterministic execution assumptions for the confirmed-v2 paper experiments.

No ticker lookup, network requests, exchange keys, orders, or portfolio state.
An OHLC bar cannot identify the order of two touches: use the adverse one.
"""
from math import isfinite

MARKET = "spot"
MODEL_ID = "spot-1m-close-v1"
ENTRY_STEP = 60
SIGNAL_STEP = 900
FEE = 0.0004           # taker fee on each executed leg
SLIPPAGE = 0.0001      # adverse percentage on each executed leg
MIN_NET_RR = 1.4


def unit_pnl(side, fill, exit_price):
    """Per-unit P&L for executed (already slipped) entry and exit, net of both fees."""
    return side * (exit_price - fill) - FEE * (fill + exit_price)


def quote(side, mark, stop, target, strict=True):
    """Return estimated entry fill, after-cost money at risk per unit, and net RR."""
    if side not in (-1, 1) or not all(isfinite(v) and v > 0 for v in (mark, stop, target)):
        return None
    fill = mark * (1 + side * SLIPPAGE)
    stop_fill = stop * (1 - side * SLIPPAGE)
    target_fill = target * (1 - side * SLIPPAGE)
    risk = side * (fill - stop_fill)
    reward = side * (target_fill - fill)
    stop_pct = side * (mark - stop) / mark
    if risk <= 0 or reward <= 0 or not 0.0025 <= stop_pct <= 0.05:
        return None
    net_risk = -unit_pnl(side, fill, stop_fill)
    net_rr = unit_pnl(side, fill, target_fill) / net_risk
    if (strict and net_rr < MIN_NET_RR) or (not strict and reward / risk < 1):
        return None
    return fill, net_risk, net_rr


def entry_quote(signal_time, bar_time, bar_close, as_of, side, stop, target, *, strict=True):
    """Fill on the CLOSE of the first 1m bar starting at a closed 15m signal.

    Caller must supply a completed SPOT 1m bar and a signal known by its close.
    Forward paper can book it during the next minute, never several minutes later.
    Replay uses the earliest booking instant. This is a modeled fill, not a live quote.
    """
    if signal_time % SIGNAL_STEP or bar_time != signal_time:
        return None
    if not bar_time + ENTRY_STEP <= as_of < bar_time + 2 * ENTRY_STEP:
        return None
    return quote(side, bar_close, stop, target, strict=strict)


def exit_on_bar(side, stop, target, open_, high, low, close, *, timed=False):
    """Exit decision for one completed *post-entry* minute. Returns slipped fill.

    A gap past the stop uses the worse opening price. A gap past a target never
    improves the target. A bar touching both levels counts as a stop.
    """
    if (side not in (-1, 1) or not all(isfinite(x) and x > 0 for x in
                                        (open_, high, low, close, stop, target)) or
            not low <= min(open_, close) <= max(open_, close) <= high or
            side * (target - stop) <= 0):
        raise ValueError("invalid exit levels or OHLC")
    if (side == 1 and low <= stop) or (side == -1 and high >= stop):
        raw = min(open_, stop) if side == 1 else max(open_, stop)
        reason = "stop"
    elif (side == 1 and high >= target) or (side == -1 and low <= target):
        reason, raw = "target", target
    elif timed:
        reason, raw = "time", close
    else:
        return None
    return reason, raw * (1 - side * SLIPPAGE)
