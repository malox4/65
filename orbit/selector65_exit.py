"""Research-only exit overlay for a *filled*, fixed full-position paper plan.

Same fixed round-trip drag as Fleet65 by default. No entry simulation, partials,
trailing, deadline-only liquidation, or broker interface. Compare matched
fixed-exit plans; do not mix these results with original ADAPTIVE exits.
"""
from collections import deque
from datetime import datetime, timedelta, timezone
from itertools import zip_longest
from math import isclose, isfinite

MINUTE = timedelta(minutes=1)
FEE = .0022
_EMPTY = object()


def _checked_rows(bars, timestamps):
    """Check every observed bar, never prices after the exit."""
    prev = None
    pairs = ((row, None) for row in bars) if timestamps is None else zip_longest(
        bars, timestamps, fillvalue=_EMPTY
    )
    for bar, time in pairs:
        if bar is _EMPTY or time is _EMPTY:
            raise ValueError("Supply one timestamp per minute bar")
        if timestamps is not None:
            if not isinstance(time, datetime) or time.utcoffset() is None:
                raise ValueError("Minute timestamps must be timezone-aware")
            time = time.astimezone(timezone.utc)
            if time.second or time.microsecond or getattr(time, "nanosecond", 0):
                raise ValueError("Timestamp must be exactly on the minute")
            if prev is not None and time - prev != MINUTE:
                raise ValueError("Missing, duplicate or out-of-order minute")
            prev = time
        try:
            o, h, l, c = (float(v) for v in bar)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError("Each bar needs numeric open, high, low, close") from error
        if not all(isfinite(x) and x > 0 for x in (o, h, l, c)) or h < max(o, l, c) or l > min(o, h, c):
            raise ValueError("Invalid minute OHLC")
        yield o, h, l, c


def simulate_stall_exit(
    bars,
    *,
    entry_price,
    direction,
    stop_price,
    target_price,
    entry_at_open=True,
    fee=FEE,
    timestamps=None,
    stall_window=30,
    max_range_r=.50,
    min_progress_r=.20,
    invalidation_price=None,
    break_even_after_r=None,
):
    """Replay a fixed initial SL and final TP after an already confirmed fill.

    'bars' is contiguous closed 1m OHLC, starting with the fill minute. Pass
    'timestamps' (aware datetime values, e.g. a UTC DatetimeIndex) to check
    cadence explicitly. Set 'entry_at_open=False' for an intrabar fill:
    an adverse wick can stop it (conservative ordering), but the fill bar
    cannot earn a TP or count as a full minute for the stagnation check.

    'stall_window' consecutive complete minute bars trigger only if their
    entire high-low range is at most 'max_range_r' AND no closed price has
    progressed 'min_progress_r' from the close just before that window
    (entry if the window starts at the open fill). Use None to disable this.
    An optional predefined 'invalidation_price' is a separate, closed-price
    trigger; it must be strictly inside the initial stop and target.

    Either trigger submits a paper market exit for the next available open.
    Existing SL/TP orders crossed at that open take priority; a wick later
    that minute cannot retroactively cancel our market exit. If both SL and
    TP are reached intra-minute with no identifiable order, SL wins.

    Optionally tighten SL to the modeled fee break-even price after a close
    at least 'break_even_after_r' in favor and beyond that break-even. The
    new stop only applies to subsequent bars and gaps may still lose money.
    R thresholds use the gross initial entry-to-stop distance. Returned
    net_r divides realized net by modeled initial risk including 'fee'.
    'exit_i' is zero-based versus the fill minute. 'exit_at' is 'OPEN' or
    'WITHIN_BAR'; use the close boundary for the latter in a portfolio.
    If the path ends first, 'net' stays None, even with a pending signal.
    """
    if isinstance(direction, bool) or direction not in (-1, 1):
        raise ValueError("Direction must be -1 or +1")
    e, stop_price, target_price, fee = map(float, (entry_price, stop_price, target_price, fee))
    if not all(isfinite(x) and x > 0 for x in (e, stop_price, target_price)) or not 0 <= fee < 1:
        raise ValueError("Invalid prices or modeled round-trip cost")
    d = int(direction)
    unit = d * (e - stop_price)
    if unit <= 0 or d * (target_price - e) <= 0:
        raise ValueError("Initial SL and TP must surround the entry")
    if stall_window is not None:
        if isinstance(stall_window, bool) or not isinstance(stall_window, int) or stall_window < 2:
            raise ValueError("Stall window must be at least two full minutes, or None")
        max_range_r, min_progress_r = float(max_range_r), float(min_progress_r)
        if not all(isfinite(x) and x > 0 for x in (max_range_r, min_progress_r)):
            raise ValueError("Stall range/progress thresholds must be positive and finite")
    if invalidation_price is not None:
        invalidation_price = float(invalidation_price)
        if not isfinite(invalidation_price) or not (
            d * (invalidation_price - stop_price) > 0
            and d * (target_price - invalidation_price) > 0
        ):
            raise ValueError("Invalidation level must be strictly between initial SL and TP")
    if break_even_after_r is not None:
        break_even_after_r = float(break_even_after_r)
        if not isfinite(break_even_after_r) or break_even_after_r <= 0:
            raise ValueError("Break-even trigger must be positive and finite")

    active_stop = stop_price
    fee_break_even = e * (1 + d * fee)
    if not isfinite(fee_break_even):
        raise ValueError("Modeled fee break-even is outside finite prices")
    armed_i = None
    signal_i = None
    trigger = None
    pending = None
    anchor = e
    recent = deque()
    last_close = None
    bars_seen = 0

    def net_at(price):
        net = d * (price - e) / e - fee
        return 0.0 if isclose(net, 0.0, abs_tol=1e-12, rel_tol=0) else net

    def reached(price, level):
        return price >= level or isclose(price, level, rel_tol=1e-12, abs_tol=0)

    def result(reason, idx=None, at=None, price=None):
        net = None if price is None else net_at(price)
        return dict(
            status="RIGHT_CENSORED" if price is None else "CLOSED",
            reason=reason,
            exit_i=idx,
            exit_at=at,
            exit_price=price,
            net=net,
            net_r=None if net is None else net / (unit / e + fee),
            fee_break_even=fee_break_even,
            active_stop=active_stop,
            break_even_armed_i=armed_i,
            signal_i=signal_i,
            trigger=trigger,
            pending_reason=pending if price is None else None,
            bars_seen=bars_seen,
            last_close=last_close,
            unrealized_net_at_last_close=(
                net_at(last_close) if price is None and last_close is not None else None
            ),
        )

    for i, (o, h, l, c) in enumerate(_checked_rows(bars, timestamps)):
        bars_seen = i + 1
        intrabar_fill = not entry_at_open and i == 0
        if i == 0:
            if entry_at_open and not isclose(e, o, rel_tol=1e-10, abs_tol=0):
                raise ValueError("Open fill price must match the first minute open")
            if intrabar_fill and not (reached(e, l) and reached(h, e)):
                raise ValueError("Intrabar fill must be within first minute OHLC")
        stop_reason = "SL" if armed_i is None else "FEE_BE_STOP"

        # Existing resting stops/targets are checked at the open first. The
        # fill bar's old open may precede an intrabar entry and is not tradable.
        if not intrabar_fill:
            if reached(d * active_stop, d * o):
                return result(stop_reason, i, "OPEN", o if d * o < d * active_stop else active_stop)
            if reached(d * o, d * target_price):
                return result("TP3", i, "OPEN", target_price)
            if pending is not None:
                return result(pending, i, "OPEN", o)

        adverse, favorable = (l, h) if d == 1 else (h, l)
        if reached(d * active_stop, d * adverse):
            return result(stop_reason, i, "WITHIN_BAR", active_stop)
        if not intrabar_fill and reached(d * favorable, d * target_price):
            return result("TP3", i, "WITHIN_BAR", target_price)

        last_close = c
        close_r = d * (c - e) / unit
        if invalidation_price is not None and reached(d * invalidation_price, d * c):
            pending, signal_i = "INVALIDATED", i
            trigger = dict(invalidation_price=invalidation_price, close_price=c, close_r=close_r)
        if intrabar_fill:
            anchor = c
            continue

        # Any updates here are from this *closed* bar, valid next minute only.
        if (
            break_even_after_r is not None
            and armed_i is None
            and reached(close_r, break_even_after_r)
            and d * (c - fee_break_even) > 0
        ):
            active_stop, armed_i = fee_break_even, i

        if pending is None and stall_window is not None:
            recent.append((h, l, c))
            if len(recent) > stall_window:
                _, _, anchor = recent.popleft()
            if len(recent) == stall_window:
                range_r = (max(r[0] for r in recent) - min(r[1] for r in recent)) / unit
                progress_r = max(0., max(d * (r[2] - anchor) for r in recent) / unit)
                if reached(max_range_r, range_r) and not reached(progress_r, min_progress_r):
                    pending, signal_i = "STALLED", i
                    trigger = dict(
                        window_minutes=stall_window,
                        range_r=range_r,
                        progress_r=progress_r,
                        close_price=c,
                        close_r=close_r,
                    )

    return result("DATA_END")
