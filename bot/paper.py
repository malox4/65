"""Бумажный счёт. Заявок на Binance нет: цена берётся со спота, плечо только в расчёте."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from math import isfinite
from pathlib import Path
import sqlite3
import threading
import time

from bot.binance import fetch_klines, fetch_ticker
from bot.history import PAIRS
from bot.signals import Bar, collect_scalps, impulse_against, pullback_setup
from bot.strategy import HOLD_HOURS, LIMIT_WAIT_BARS, SCANNER
from bot.universe import load_universe
from bot.signal_quality import FEE, SLIPPAGE, signal_key
from bot.execution import ENTRY_STEP, MARKET, MODEL_ID, entry_quote, exit_on_bar, unit_pnl
from bot.paper_schema import SCHEMA_VERSION, ensure_schema

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "paper_spot_1m_v1.db"
SYMBOL = "BTCUSDT"
START_EQUITY = 2000.0
MAX_LEVERAGE = 20.0
RISK_FRACTION = 0.02  # planned stop risk per position
SAME_SIDE_RISK_MULTIPLIER = 2.0
TAKER_FEE = FEE
MAKER_FEE = 0.0002
ENTRY_SLIPPAGE = SLIPPAGE
MIN_EQUITY = 15.0
MAX_OPEN = 3
PAUSED = False
MAX_TRADE_LEVERAGE = 2.5
MIN_STOP_PCT = 0.0025
MIN_REWARD_RATIO = 1.0
LOSS_COOLDOWN_SECONDS = 5 * 60  # быстрее повтор после стопа
SCALP_HOLD_SECONDS = HOLD_HOURS * 60 * 60
STRATEGY_NAME = MODEL_ID
DAY_TRADE_MAX = 20

_lock = threading.Lock()
_status = {
    "note": "Собираю топ монет",
    "error": "",
    "mark": None,
    "lastBar": None,
    "watched": 0,
    "source": "",
    "replayed": False,
    "marks": {},
    "cycle_last_started": None,
    "cycle_last_completed": None,
    "cycle_errors": 0,
    "market_data_errors": 0,
    "market_error_at": None,
}
_universe = {"at": 0.0, "symbols": [], "source": ""}


def snapshot() -> dict:
    with _lock:
        note = _status["note"]
        error = _status["error"]
        marks = dict(_status["marks"])
        watched = _status["watched"]
        source = _status["source"]
        health = {
            "cycleLastStartedAt": _status["cycle_last_started"],
            "cycleLastCompletedAt": _status["cycle_last_completed"],
            "cycleErrors": _status["cycle_errors"],
            "marketDataErrors": _status["market_data_errors"],
            "lastMarketDataErrorAt": _status["market_error_at"],
        }
    connection = _connect()
    try:
        account = _account(connection)
        positions = []
        unrealized = 0.0
        for position in _open_trades(connection):
            mark = marks.get(position["symbol"])
            floating = _unrealized(position, mark) if mark else 0.0
            unrealized += floating
            positions.append({**position, "unrealized": round(floating, 2), "mark": mark})
        trades = [
            _trade_dict(row)
            for row in connection.execute(
                "SELECT * FROM trades WHERE status != 'open' ORDER BY id DESC LIMIT 40"
            )
        ]
        result = _result_line(connection)
        summary = _summary(connection)
        day_n = _day_trades(connection)
        side_risk = _open_stop_risk_by_side(positions)
    finally:
        connection.close()
    day_pnl = account["equity"] + unrealized - account["day_start"]
    return {
        "start": START_EQUITY,
        "equity": round(account["equity"], 2),
        "dayPnl": round(day_pnl, 2),
        "dayTrades": day_n,
        "dayTradeAim": [0, DAY_TRADE_MAX],
        "halted": account["equity"] < MIN_EQUITY,
        "note": error or note,
        "positions": positions,
        "position": positions[0] if positions else None,
        "trades": trades,
        "symbol": positions[0]["symbol"] if positions else None,
        "watched": watched,
        "source": source,
        "result": result,
        "leverageCap": MAX_LEVERAGE,
        "maxOpen": MAX_OPEN,
        "risk": RISK_FRACTION,
        "maxSameSideRiskFraction": RISK_FRACTION * SAME_SIDE_RISK_MULTIPLIER,
        "openPlannedStopRisk": side_risk,
        "schemaVersion": SCHEMA_VERSION,
        "paused": PAUSED,
        "summary": summary,
        "executionModel": MODEL_ID,
        "health": health,
    }


def _summary(connection: sqlite3.Connection) -> dict:
    rows = connection.execute("SELECT status, pnl, reason FROM trades WHERE status != 'open'").fetchall()
    out = {}
    for key in ("mix", "volume", "old"):
        out[key] = {"n": 0, "target": 0, "stop": 0, "time": 0, "pnl": 0.0}
    for row in rows:
        reason = row["reason"] or ""
        if reason.startswith(("микс", "confirmed-v2", MODEL_ID)):
            key = "mix"
        elif reason.startswith(("объём", "SMC", "watch")):
            key = "volume"
        else:
            key = "old"
        bucket = out[key]
        bucket["n"] += 1
        if row["status"] in bucket:
            bucket[row["status"]] += 1
        bucket["pnl"] = round(bucket["pnl"] + (row["pnl"] or 0.0), 2)
    return out


def _record_market_data_error() -> None:
    with _lock:
        _status["market_data_errors"] += 1
        _status["market_error_at"] = _now()


def step() -> None:
    with _lock:
        _status["cycle_last_started"] = _now()
    try:
        _step()
    except Exception as error:
        with _lock:
            _status["cycle_errors"] += 1
            _status["error"] = f"Цикл остановился на ошибке: {error}"
    else:
        with _lock:
            _status["cycle_last_completed"] = _now()


def start() -> None:
    thread = threading.Thread(target=_loop, name="paper-trader", daemon=True)
    thread.start()


def _loop() -> None:
    while True:
        step()
        threading.Event().wait(15)


def _step() -> None:
    with _lock:
        _status["watched"] = len(PAIRS)
        _status["source"] = "50 монет стратегии"
        _status["error"] = ""
    connection = _connect()
    try:
        account = _adopt_strategy(connection, _roll_day(_account(connection), connection))
        position = _open_trade(connection)
        if not _status["replayed"]:
            with _lock:
                _status["note"] = "Смотрю сильные сигналы по 50 монетам..."
            replay_note = None
            with _lock:
                _status["replayed"] = True
                clock_now = _closed_clock()
                if clock_now is not None:
                    _status["lastBar"] = clock_now
                if replay_note:
                    _status["note"] = replay_note
            position = _open_trade(connection)
        opens = _open_trades(connection)
        marks = {}
        missing_market_data = False
        for position in opens:
            mark, complete = _manage_closed(connection, position, int(time.time()))
            if mark is not None:
                marks[position["symbol"]] = mark
            if not complete:
                _record_market_data_error()
                missing_market_data = True
        with _lock:
            _status["marks"] = marks
        opens = _open_trades(connection)
        account = _account(connection)
        clock = _closed_clock()
        fresh = clock is not None and clock != _status["lastBar"]
        names = ", ".join(_pair(position["symbol"]) for position in opens)
        note = None
        if PAUSED:
            note = "Пауза: новых входов нет"
            if opens:
                note += f". Веду {names} до стопа, цели или времени"
        elif missing_market_data:
            note = "Пробел в минутных свечах: новых входов нет"
        elif account["equity"] < MIN_EQUITY and not opens:
            note = "Счёт меньше 15 USDT. Новых входов нет"
        else:
            note = _take_signals(connection, account)
            opens = _open_trades(connection)
            if opens and note is None:
                names = ", ".join(_pair(position["symbol"]) for position in opens)
                note = f"Открыты {names}. Жду стоп, цель или {HOLD_HOURS} ч"
        with _lock:
            if fresh and clock is not None:
                _status["lastBar"] = clock
            if note is not None:
                _status["note"] = note
    finally:
        connection.close()


def _day_trades(connection: sqlite3.Connection, day: str | None = None) -> int:
    """Count entries belonging to a single UTC date (not open positions)."""
    day = day or _account(connection)["day"]
    return connection.execute(
        "SELECT COUNT(*) FROM trades WHERE opened_at >= ? AND opened_at < date(?, '+1 day')",
        (day, day),
    ).fetchone()[0]


def _open_stop_risk_by_side(positions: list[dict]) -> dict[str, float | None]:
    """Sum modeled stop losses independently by direction, never netting a hedge."""
    totals: dict[str, float | None] = {"long": 0.0, "short": 0.0}
    for position in positions:
        direction = position["side"]
        if direction not in totals:
            return {"long": None, "short": None}
        if totals[direction] is None:
            continue
        fill, stop, qty = position["entry"], position["stop"], position["qty"]
        if not all(isinstance(v, (int, float)) and isfinite(v) and v > 0 for v in (fill, stop, qty)):
            totals[direction] = None
            continue
        side = 1 if direction == "long" else -1
        slipped_stop = stop * (1 - side * ENTRY_SLIPPAGE)
        entry_fee = position["entryFee"]
        if entry_fee is None:
            entry_fee = qty * fill * TAKER_FEE
        if not (isinstance(entry_fee, (int, float)) and isfinite(entry_fee) and entry_fee >= 0):
            totals[direction] = None
            continue
        risk = side * (fill - slipped_stop) * qty + entry_fee + slipped_stop * qty * TAKER_FEE
        if not isfinite(risk):
            totals[direction] = None
            continue
        total = totals[direction] + max(0.0, risk)
        totals[direction] = total if isfinite(total) else None
    return totals


def _reserve_signal(
    connection: sqlite3.Connection, item: dict, mark: float, plan: tuple, *,
    entry_time: int,
) -> bool:
    """One short SQLite write transaction. Market-data I/O must happen before it."""
    symbol, side = item["symbol"], item["side"]
    signal_time = int(item["entryTime"])
    key = signal_key(symbol, item["pattern"], side, signal_time)
    fill, unit_risk, _ = plan
    if side not in (-1, 1) or not all(isfinite(x) and x > 0 for x in (mark, fill, unit_risk)):
        return False

    try:
        with connection:
            # Reserve the SQLite writer *before* reading portfolio state. A
            # second worker must see the first worker's entries, fees and caps.
            connection.execute("BEGIN IMMEDIATE")
            now = int(time.time())
            filled_at = int(entry_time)
            if not (signal_time + ENTRY_STEP == filled_at <= now < signal_time + 2 * ENTRY_STEP):
                return False
            if PAUSED:
                return False
            # Keep one authoritative UTC session; never use stale caller equity.
            connection.execute(
                "UPDATE account SET day = ?, day_start = equity WHERE id = 1 AND day <> ?",
                (_stamp(now)[:10], _stamp(now)[:10]),
            )
            account = _account(connection)
            equity = account["equity"]
            if not isfinite(equity) or equity < MIN_EQUITY:
                return False
            if _day_trades(connection, _stamp(filled_at)[:10]) >= DAY_TRADE_MAX:
                return False
            opens = _open_trades(connection)
            if len(opens) >= MAX_OPEN or any(p["symbol"] == symbol for p in opens):
                return False
            if _symbol_cooling(connection, symbol) or connection.execute(
                "SELECT 1 FROM trades WHERE signal_id = ?", (key,),
            ).fetchone():
                return False
            used = sum(p["notional"] for p in opens)
            direction = "long" if side > 0 else "short"
            side_risk = _open_stop_risk_by_side(opens)[direction]
            if side_risk is None:
                return False
            side_fraction = RISK_FRACTION * SAME_SIDE_RISK_MULTIPLIER
            # A new position contributes notional * unit_risk / fill. Its
            # entry fee lowers equity, therefore also this direction's budget.
            same_side_notional = (equity * side_fraction - side_risk) / (
                unit_risk / fill + side_fraction * TAKER_FEE
            )
            # Bound notional on equity *after* the entry fee. The risk budget
            # uses quote's fee/slippage-adjusted unit loss; gaps can exceed it.
            notional = min(
                (equity * MAX_LEVERAGE - used) / (1 + TAKER_FEE * MAX_LEVERAGE),
                equity * MAX_TRADE_LEVERAGE / (1 + TAKER_FEE * MAX_TRADE_LEVERAGE),
                equity * RISK_FRACTION * fill / unit_risk,
                same_side_notional,
            )
            if notional < 10:
                return False
            setup = {"side": direction, "stop": float(item["stop"]),
                     "target": float(item["target"]), "time": filled_at,
                     "text": f"{MODEL_ID} {item['letter']}: {item['name']}"}
            _open(connection, account, setup, mark, symbol, when=_stamp(filled_at),
                  fill=fill, notional=notional, signal_id=key, commit=False)
            return True
    except sqlite3.IntegrityError:
        # A duplicate is a no-op (including its fee); unrelated constraints
        # are not quietly interpreted as a duplicate.
        if connection.execute("SELECT 1 FROM trades WHERE signal_id = ?", (key,)).fetchone():
            return False
        raise


def _take_signals(connection: sqlite3.Connection, account: dict) -> str:
    """Only model timely signals on the exact closed spot minute used by the replay."""
    board = SCANNER.snapshot()
    if not board["updated"]:
        return "Жду первый разбор рынка"
    opened = []
    for item in board["strong"]:
        if not item.get("paperEligible") or item.get("outcome", {}).get("status") != "active":
            continue
        symbol, signal_at = item["symbol"], int(item["entryTime"])
        entry_at = signal_at + ENTRY_STEP
        now = int(time.time())
        seen = item.get("paperSeenAt", board["updated"])
        if not signal_at <= seen < entry_at or not entry_at <= now < entry_at + ENTRY_STEP:
            continue
        if connection.execute("SELECT 1 FROM trades WHERE signal_id = ?", (
            signal_key(symbol, item["pattern"], item["side"], signal_at),
        )).fetchone():
            continue
        try:
            candles = fetch_klines(symbol, "1m", 1, end_time=entry_at * 1000 - 1, market=MARKET)
        except (RuntimeError, OSError, ValueError, KeyError):
            _record_market_data_error()
            continue
        if len(candles) != 1:
            _record_market_data_error()
            continue
        candle = candles[0]
        bar_time = int(candle.open_time.timestamp())
        as_of = int(time.time())
        if (int(candle.close_time.timestamp()) != bar_time + ENTRY_STEP - 1
                or candle.close_time.timestamp() > as_of):
            continue
        plan = entry_quote(signal_at, bar_time, candle.close, as_of, item["side"],
                           float(item["stop"]), float(item["target"]))
        if plan is not None and _reserve_signal(connection, item, candle.close, plan, entry_time=entry_at):
            opened.append(_pair(symbol))
    if opened:
        return "Новые бумажные позиции: " + ", ".join(opened)
    return "Слежу за подтверждёнными сигналами"


def _limit_alive(symbol: str, side: str, entry: float, stop: float, since: int) -> bool:
    """Лимит жив, если после сигнала цена коснулась входа и на той же свече не пробила стоп."""
    try:
        candles = fetch_klines(symbol, "1m", 40)
    except Exception:
        return False
    for candle in candles:
        if candle.close_time.timestamp() < since:
            continue
        if side == "long":
            if candle.low <= stop:
                return False
            if candle.low <= entry:
                return True
        elif candle.high >= stop:
            return False
        elif candle.high >= entry:
            return True
    return False


def _scan(connection: sqlite3.Connection, account: dict, symbols: list[str], source: str) -> tuple[str, int]:
    found = []
    errors = 0
    btc_live = _bars(fetch_klines("BTCUSDT", "15m", 80), closed_only=False)
    btc_minutes = _bars(fetch_klines("BTCUSDT", "1m", 20), closed_only=False)
    btc = btc_live[:-1] if btc_live and _still_open(btc_live[-1], 900) else btc_live
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(_inspect, symbol, btc) for symbol in symbols]
        for future in as_completed(futures):
            item = future.result()
            if item is None:
                errors += 1
            elif item["setup"]:
                found.append(item)
            else:
                found.append(item)
    ready = [
        item for item in found
        if item["setup"]
        and item["symbol"] not in {position["symbol"] for position in _open_trades(connection)}
        and not _symbol_cooling(connection, item["symbol"])
        and _still_at_entry(item["setup"], item["mark"])
    ]
    if len(_open_trades(connection)) >= MAX_OPEN:
        return f"Уже {MAX_OPEN} монеты. Новую не добавляю", len(found)
    locked = {side for side in ("long", "short") if _side_locked(connection, side)}
    blocked_lock = False
    blocked_impulse = None
    kept = []
    for item in ready:
        side = item["setup"]["side"]
        if side in locked:
            blocked_lock = True
            continue
        if impulse_against(btc_live[-2:], btc_minutes, side):
            blocked_impulse = side
            continue
        kept.append(item)
    ready = kept
    if ready:
        pick = min(ready, key=lambda item: abs(item["mark"] - item["setup"]["entry"]) / item["setup"]["entry"])
        _open(connection, account, pick["setup"], pick["mark"], pick["symbol"])
        return f"Откат {_pair(pick['symbol'])}. Стоп за ликвидностью. {pick['setup']['text']}", len(found)
    if blocked_impulse == "long":
        note = "Биткоин уже идёт вниз. Лонг не беру"
    elif blocked_impulse == "short":
        note = "Биткоин уже идёт вверх. Шорт не беру"
    elif blocked_lock:
        note = "В эту сторону уже заходили. Следующий такой вход через 30 минут"
    else:
        note = f"Откат: проверил {len(found)} из {len(symbols)}, {source}. Входа нет"
    if errors:
        note += f". Не ответили: {errors}"
    return note, len(found)


def _inspect(symbol: str, btc: list[Bar]) -> dict | None:
    try:
        minutes = _bars(fetch_klines(symbol, "1m", 30), closed_only=False)
        if len(minutes) < 5:
            return None
        forming = minutes[-1]
        closed = minutes[:-1] if _still_open(forming, 60) else minutes
        structure = _bars(fetch_klines(symbol, "15m", 80), closed_only=True)
        structure = [bar for bar in structure if bar.time + 900 <= closed[-1].time + 60]
        guide = [bar for bar in btc if bar.time + 900 <= closed[-1].time + 60]
        return {
            "symbol": symbol,
            "mark": forming.close,
            "setup": pullback_setup(closed[-5:], structure, guide, symbol),
        }
    except Exception:
        return None


def _replay(connection: sqlite3.Connection, symbols: list[str]) -> str:
    books = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(_scalp_book, symbol) for symbol in symbols]
        for future in as_completed(futures):
            book = future.result()
            if book:
                books.append(book)
    events = []
    for symbol, minutes, setups in books:
        for setup in setups:
            events.append((setup["time"], symbol, setup, minutes[setup["path_from"]:]))
    events.sort(key=lambda item: (item[0], item[1]))
    cool_until = 0
    busy_until = 0
    for when, symbol, setup, path in events:
        account = _account(connection)
        if _halted(account) or _open_trade(connection):
            break
        if when <= busy_until or when < cool_until:
            continue
        _open(connection, account, setup, setup["entry"], symbol, _stamp(when))
        position = _open_trade(connection)
        if position is None:
            continue
        outcome = _walk(path, position)
        if outcome is None:
            break
        status, price, exit_time = outcome
        _close(connection, position, status, price, _stamp(exit_time))
        busy_until = exit_time
        if status == "stop":
            cool_until = exit_time + LOSS_COOLDOWN_SECONDS
    return _result_line(connection) or "Скальп 1m: на закрытых свечах входа не было"


def _scalp_book(symbol: str):
    try:
        minutes = _bars(fetch_klines(symbol, "1m", 500), closed_only=True)
        fives = _bars(fetch_klines(symbol, "5m", 120), closed_only=True)
        return symbol, minutes, collect_scalps(minutes, fives)
    except Exception:
        return None


def _walk(path: list[Bar], position: dict):
    held = 0
    for bar in path:
        held += 1
        if position["side"] == "long":
            if bar.low <= position["stop"]:
                return "stop", position["stop"], bar.time
            if bar.high >= position["target"]:
                return "target", position["target"], bar.time
        else:
            if bar.high >= position["stop"]:
                return "stop", position["stop"], bar.time
            if bar.low <= position["target"]:
                return "target", position["target"], bar.time
        if held >= 45:
            return "time", bar.close, bar.time
    return None


def _result_line(connection: sqlite3.Connection) -> str:
    rows = connection.execute("SELECT status, pnl, reason FROM trades WHERE status != 'open'").fetchall()
    if not rows:
        return f"Депозит {START_EQUITY:.0f} USDT. Сделок ещё нет"
    mix, old = [], []
    for row in rows:
        (mix if (row["reason"] or "").startswith(("микс", "confirmed-v2")) else old).append(row)

    def fmt(group: list) -> str:
        pnl = sum(row["pnl"] or 0 for row in group)
        wins = sum(row["status"] == "target" for row in group)
        stops = sum(row["status"] == "stop" for row in group)
        timed = sum(row["status"] == "time" for row in group)
        sign = "+" if pnl > 0 else ""
        return f"{len(group)} закрытых, цель {wins}, стоп {stops}, время {timed}, {sign}{pnl:.2f} USDT"

    parts = [f"Депозит {START_EQUITY:.0f} USDT. " + (fmt(mix) if mix else "Сделок по стратегии ещё нет")]
    if old:
        parts.append(f"Старый журнал сохранён: {fmt(old)}")
    return ". ".join(parts)


def _trade_count(connection: sqlite3.Connection) -> int:
    return connection.execute("SELECT COUNT(*) FROM trades").fetchone()[0]


def _cached_universe() -> tuple[list[str], str]:
    now = time.time()
    if _universe["symbols"] and now - _universe["at"] < 3600:
        return _universe["symbols"], _universe["source"]
    try:
        symbols, source = load_universe()
    except Exception:
        if _universe["symbols"]:
            return _universe["symbols"], _universe["source"]
        raise
    _universe["symbols"] = symbols
    _universe["source"] = source
    _universe["at"] = now
    return symbols, source


def _live(symbol: str) -> tuple[float | None, Bar | None]:
    try:
        ticker = fetch_ticker(symbol, "spot")
        trigger = _bars(fetch_klines(symbol, "5m", 3), closed_only=False)
        return float(ticker["lastPrice"]), trigger[-1]
    except Exception:
        return None, None


def _closed_clock() -> int | None:
    try:
        trigger = _bars(fetch_klines("BTCUSDT", "1m", 3), closed_only=False)
    except Exception:
        return None
    if not trigger:
        return None
    forming = trigger[-1]
    closed = trigger[:-1] if _still_open(forming, 60) else trigger
    return closed[-1].time if closed else None


def _pair(symbol: str) -> str:
    return symbol[:-4] + "/USDT" if symbol.endswith("USDT") else symbol


def _manage_closed(connection, position, as_of):
    """Replay only contiguous closed spot minutes; never step over a missing candle."""
    entry_at = position["entryTime"]
    timeout = entry_at + SCALP_HOLD_SECONDS
    close_through = min(as_of // ENTRY_STEP * ENTRY_STEP, timeout)
    count = (close_through - entry_at) // ENTRY_STEP
    if count <= 0:
        return position["entry"], True
    try:
        candles = fetch_klines(position["symbol"], "1m", count,
                               end_time=close_through * 1000 - 1, market=MARKET)
    except (RuntimeError, OSError, ValueError, KeyError):
        return None, False
    side = 1 if position["side"] == "long" else -1
    mark = None
    for index, candle in enumerate(candles):
        start = int(candle.open_time.timestamp())
        if (start != entry_at + index * ENTRY_STEP
                or int(candle.close_time.timestamp()) != start + ENTRY_STEP - 1
                or candle.close_time.timestamp() > close_through):
            return mark, False
        mark = candle.close
        end = start + ENTRY_STEP
        result = exit_on_bar(side, position["stop"], position["target"],
                             candle.open, candle.high, candle.low, candle.close, timed=end >= timeout)
        if result is not None:
            status, price = result
            _close(connection, position, status, price, when=_stamp(end))
            return mark, True
    return mark, len(candles) == count


def _manage(connection: sqlite3.Connection, position: dict, bar: Bar, mark: float) -> None:
    probe = bar
    if bar.time <= position["entryTime"] + 60:
        probe = Bar(bar.time, mark, mark, mark, mark, 0)
    if position["side"] == "long":
        stop_hit = probe.low <= position["stop"]
        target_hit = probe.high >= position["target"]
    else:
        stop_hit = probe.high >= position["stop"]
        target_hit = probe.low <= position["target"]
    long = position["side"] == "long"
    slip = 1 - ENTRY_SLIPPAGE if long else 1 + ENTRY_SLIPPAGE
    if stop_hit:
        base = min(probe.open, position["stop"]) if long else max(probe.open, position["stop"])
        _close(connection, position, "stop", base * slip)
    elif target_hit:
        _close(connection, position, "target", position["target"] * slip)
    elif bar.time >= position["entryTime"] + SCALP_HOLD_SECONDS:
        _close(connection, position, "time", mark * slip)


def _still_at_entry(setup: dict, mark: float) -> bool:
    near = abs(mark - setup["entry"]) / setup["entry"] <= 0.0015
    if setup["side"] == "long":
        return near and setup["stop"] < mark < setup["target"]
    return near and setup["target"] < mark < setup["stop"]


def _open(
    connection: sqlite3.Connection,
    account: dict,
    setup: dict,
    mark: float,
    symbol: str,
    when: str | None = None,
    fill: float | None = None,
    fee_rate: float | None = None,
    notional: float | None = None,
    signal_id: str | None = None,
    commit: bool = True,
) -> None:
    equity = account["equity"]
    price = fill if fill is not None else mark * (1 + ENTRY_SLIPPAGE if setup["side"] == "long" else 1 - ENTRY_SLIPPAGE)
    stop_pct = abs(price - setup["stop"]) / price
    if stop_pct <= 0:
        return
    if notional is None:
        notional = min(equity * MAX_LEVERAGE, equity * RISK_FRACTION / stop_pct)
    if notional < 10:
        return
    qty = notional / price
    leverage = notional / equity
    fee = notional * (TAKER_FEE if fee_rate is None else fee_rate)
    connection.execute("UPDATE account SET equity = equity - ? WHERE id = 1", (fee,))
    connection.execute(
        """
        INSERT INTO trades (
            symbol, side, status, reason, entry, stop, target, qty, notional, leverage, opened_at, entry_time, signal_id, entry_fee
        ) VALUES (?, ?, 'open', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            symbol,
            setup["side"],
            setup["text"],
            price,
            setup["stop"],
            setup["target"],
            qty,
            notional,
            leverage,
            _now() if when is None else when,
            setup["time"],
            signal_id,
            fee,
        ),
    )
    if commit:
        connection.commit()


def _close(connection: sqlite3.Connection, position: dict, status: str, price: float, when: str | None = None) -> None:
    if position["side"] == "long":
        gross = (price - position["entry"]) * position["qty"]
    else:
        gross = (position["entry"] - price) * position["qty"]
    exit_fee = position["qty"] * price * TAKER_FEE
    entry_fee = position.get("entryFee")
    if entry_fee is None:
        entry_fee = position["notional"] * TAKER_FEE
    if position.get("reason", "").startswith(MODEL_ID):
        pnl = position["qty"] * unit_pnl(1 if position["side"] == "long" else -1,
                                          position["entry"], price)
    else:
        pnl = gross - exit_fee - entry_fee
    updated = connection.execute(
        """
        UPDATE trades
        SET status = ?, closed_at = ?, exit_price = ?, pnl = ?
        WHERE id = ? AND status = 'open'
        """,
        (status, _now() if when is None else when, price, pnl, position["id"]),
    )
    if updated.rowcount:
        connection.execute("UPDATE account SET equity = equity + ? WHERE id = 1", (gross - exit_fee,))
    connection.commit()


def _adopt_strategy(connection: sqlite3.Connection, account: dict) -> dict:
    # Never reset money just because a label changed. The strategy series and
    # its history live in their own database; a different series needs a new DB.
    with connection:
        connection.execute(
            "UPDATE account SET strategy = ? WHERE id = 1 AND strategy IS NULL",
            (STRATEGY_NAME,),
        )
        row = connection.execute("SELECT strategy FROM account WHERE id = 1").fetchone()
        if not row or row["strategy"] != STRATEGY_NAME:
            raise ValueError("Incompatible paper series; use a separate paper database")
    return _account(connection)


def _account(connection: sqlite3.Connection) -> dict:
    row = connection.execute("SELECT equity, day, day_start FROM account WHERE id = 1").fetchone()
    if row is None:
        raise RuntimeError("Paper account not initialized")
    return dict(row)


def _roll_day(account: dict, connection: sqlite3.Connection) -> dict:
    today = _today()
    if account["day"] != today:
        with connection:
            connection.execute(
                "UPDATE account SET day = ?, day_start = equity WHERE id = 1 AND day <> ?",
                (today, today),
            )
    return _account(connection)


def _open_trades(connection: sqlite3.Connection) -> list[dict]:
    return [
        _trade_dict(row)
        for row in connection.execute("SELECT * FROM trades WHERE status = 'open' ORDER BY id")
    ]


def _open_trade(connection: sqlite3.Connection) -> dict | None:
    row = connection.execute("SELECT * FROM trades WHERE status = 'open' ORDER BY id DESC LIMIT 1").fetchone()
    return _trade_dict(row) if row else None


def _trade_dict(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "symbol": row["symbol"] if "symbol" in row.keys() else SYMBOL,
        "side": row["side"],
        "status": row["status"],
        "reason": row["reason"],
        "entry": row["entry"],
        "stop": row["stop"],
        "target": row["target"],
        "qty": row["qty"],
        "notional": row["notional"],
        "entryFee": row["entry_fee"],
        "leverage": row["leverage"],
        "openedAt": row["opened_at"],
        "entryTime": row["entry_time"],
        "closedAt": row["closed_at"],
        "exit": row["exit_price"],
        "pnl": None if row["pnl"] is None else round(row["pnl"], 2),
    }


def _halted(account: dict) -> bool:
    return account["equity"] < MIN_EQUITY


def _side_locked(connection: sqlite3.Connection, side: str) -> bool:
    row = connection.execute(
        """
        SELECT opened_at, closed_at, status FROM trades
        WHERE side = ?
        ORDER BY id DESC LIMIT 1
        """,
        (side,),
    ).fetchone()
    if row is None:
        return False
    stamps = [row["opened_at"]]
    if row["status"] == "stop" and row["closed_at"]:
        stamps.append(row["closed_at"])
    latest = max(datetime.fromisoformat(stamp) for stamp in stamps if stamp)
    return (datetime.now(timezone.utc) - latest).total_seconds() < LOSS_COOLDOWN_SECONDS


def _symbol_cooling(connection: sqlite3.Connection, symbol: str) -> bool:
    row = connection.execute(
        """
        SELECT closed_at, status FROM trades
        WHERE symbol = ? AND status != 'open'
        ORDER BY id DESC LIMIT 1
        """,
        (symbol,),
    ).fetchone()
    if row is None or row["status"] != "stop" or not row["closed_at"]:
        return False
    closed = datetime.fromisoformat(row["closed_at"])
    return (datetime.now(timezone.utc) - closed).total_seconds() < LOSS_COOLDOWN_SECONDS


def _cooling_down(connection: sqlite3.Connection) -> bool:
    row = connection.execute(
        "SELECT closed_at, status FROM trades WHERE status != 'open' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row is None or row["status"] != "stop" or not row["closed_at"]:
        return False
    closed = datetime.fromisoformat(row["closed_at"])
    return (datetime.now(timezone.utc) - closed).total_seconds() < LOSS_COOLDOWN_SECONDS


def _unrealized(position: dict, mark: float) -> float:
    if position["side"] == "long":
        gross = (mark - position["entry"]) * position["qty"]
    else:
        gross = (position["entry"] - mark) * position["qty"]
    return gross - position["qty"] * mark * TAKER_FEE


def _bars(candles, closed_only: bool) -> list[Bar]:
    now = datetime.now(timezone.utc)
    chosen = candles
    if closed_only:
        chosen = [candle for candle in candles if candle.close_time <= now]
    return [
        Bar(
            int(candle.open_time.timestamp()),
            candle.open,
            candle.high,
            candle.low,
            candle.close,
            candle.volume,
        )
        for candle in chosen
    ]


def _still_open(bar: Bar, seconds: int) -> bool:
    return datetime.now(timezone.utc).timestamp() < bar.time + seconds


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=10)
    connection.row_factory = sqlite3.Row
    try:
        ensure_schema(connection, equity=START_EQUITY, day=_today(), strategy=STRATEGY_NAME)
    except BaseException:
        connection.close()
        raise
    return connection


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _stamp(unix: int) -> str:
    return datetime.fromtimestamp(unix, tz=timezone.utc).isoformat(timespec="seconds")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
