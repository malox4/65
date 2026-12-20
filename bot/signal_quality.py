"""Signal eligibility rules; execution costs and quotes live in bot.execution."""
from math import isfinite

# Preserve the existing public imports for paper and notebook callers.
from bot.execution import FEE, SLIPPAGE, MIN_NET_RR, quote

CORE = frozenset({"squeeze", "head_shoulders", "double"})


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
