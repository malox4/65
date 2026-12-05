"""Common rules for paper trading and closed-candle observation."""
from math import isfinite

CORE = frozenset({"squeeze", "head_shoulders", "double"})
FEE = 0.0004
SLIPPAGE = 0.0001
MIN_NET_RR = 1.4


def signal_key(symbol, pattern, side, close_time):
    return f"{symbol}:{pattern}:{side}:{int(close_time)}"


def confirmed(signal):
    return (
        signal["pattern"] in CORE
        and signal["h1"] == signal["h4"] == 1
        and signal["btc_h1"] >= 0
        and isfinite(signal["atr_rank"])
        and signal["atr_rank"] >= 0.75
    )


def quote(side, mark, stop, target, strict=True):
    """Return estimated fill, net risk per unit, and net reward/risk."""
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
    net_risk = risk + FEE * (fill + stop_fill)
    net_reward = reward - FEE * (fill + target_fill)
    net_rr = net_reward / net_risk
    if (strict and net_rr < MIN_NET_RR) or (not strict and reward / risk < 1):
        return None
    return fill, net_risk, net_rr
