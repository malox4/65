"""Локальная страница графика. Свечи проксируются с публичного Binance: спот или фьючерсы USDT-M."""

from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
import threading
import time
from urllib.parse import parse_qs, urlparse

from bot.binance import fetch_klines, fetch_ticker
from bot import correlation as corr_api
from bot import news as news_api
from bot.paper import snapshot, start as start_paper
from bot.strategy import SCANNER, STATS_PATH, analyze as analyze_coin

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
HOST = "127.0.0.1"
PORT = 8765
INTERVALS = {
    "1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d", "3d", "1w", "1M",
}
SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{5,20}$")
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
}


class CoinRequestCache:
    """Bound fallback computation for symbols absent from the scanner."""
    def __init__(self, ttl=120, capacity=64, interval=2, clock=time.monotonic):
        self.ttl = ttl
        self.capacity = capacity
        self.interval = interval
        self.clock = clock
        self.lock = threading.Lock()
        self.items = OrderedDict()
        self.running = False
        self.next_allowed = 0.0

    def get(self, symbol, analyze):
        with self.lock:
            now = self.clock()
            item = self.items.get(symbol)
            if item and now < item[0]:
                self.items.move_to_end(symbol)
                return item[1]
            if self.running or now < self.next_allowed:
                return None
            self.running = True
            self.next_allowed = now + self.interval
        try:
            try:
                answer = analyze(symbol)
            except (OSError, RuntimeError, ValueError) as error:
                answer = {"error": f"Не удалось обновить анализ: {error}"}
            with self.lock:
                self.items[symbol] = (self.clock() + self.ttl, answer)
                self.items.move_to_end(symbol)
                while len(self.items) > self.capacity:
                    self.items.popitem(last=False)
            return answer
        finally:
            with self.lock:
                self.running = False


COIN_REQUESTS = CoinRequestCache()


class ChartHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/klines":
                self._klines(parse_qs(parsed.query))
            elif parsed.path == "/api/ticker":
                self._ticker(parse_qs(parsed.query))
            elif parsed.path == "/api/paper":
                self._json(snapshot())
            elif parsed.path == "/api/strategy":
                self._json(SCANNER.snapshot())
            elif parsed.path == "/api/strategy/coin":
                symbol = _symbol(parse_qs(parsed.query))
                cached = SCANNER.coin(symbol)
                if cached is not None and not cached.get("error"):
                    self._json(cached)
                else:
                    answer = COIN_REQUESTS.get(symbol, analyze_coin)
                    if answer is None:
                        self._json({"error": "Анализ занят; повторите запрос позже"}, 429)
                    else:
                        self._json(answer)
            elif parsed.path == "/api/strategy/stats":
                self._json(json.loads(STATS_PATH.read_text(encoding="utf-8")) if STATS_PATH.exists() else {"error": "отчёт не собран"})
            elif parsed.path == "/api/strategy/families":
                families = STATS_PATH.with_name("families.json")
                self._json(json.loads(families.read_text(encoding="utf-8")) if families.exists() else {"error": "сводка не собрана"})
            elif parsed.path == "/api/correlation":
                self._json(corr_api.snapshot())
            elif parsed.path == "/api/correlation/coin":
                self._json(corr_api.coin(_symbol(parse_qs(parsed.query))) or {"error": "нет данных по связи с BTC"})
            elif parsed.path == "/api/news":
                self._json(news_api.snapshot())
            else:
                self._file(parsed.path)
        except ValueError as error:
            self._json({"error": str(error)}, 400)
        except RuntimeError as error:
            self._json({"error": str(error)}, 502)

    def _klines(self, query):
        symbol = _symbol(query)
        interval = _one(query, "interval", "1h")
        if interval not in INTERVALS:
            raise ValueError("Неизвестный таймфрейм")
        limit = int(_one(query, "limit", "500"))
        if limit < 1 or limit > 1000:
            raise ValueError("limit должен быть от 1 до 1000")
        end_time = _one(query, "endTime")
        candles = fetch_klines(
            symbol,
            interval,
            limit,
            int(end_time) if end_time else None,
            _market(query),
        )
        self._json([
            {
                "time": int(candle.open_time.timestamp()),
                "open": candle.open,
                "high": candle.high,
                "low": candle.low,
                "close": candle.close,
                "volume": candle.volume,
            }
            for candle in candles
        ])

    def _ticker(self, query):
        self._json(fetch_ticker(_symbol(query), _market(query)))

    def _file(self, path):
        relative = "index.html" if path in {"", "/"} else path.lstrip("/")
        target = (WEB / relative).resolve()
        if target != WEB.resolve() and WEB.resolve() not in target.parents:
            self.send_error(404)
            return
        if not target.is_file():
            self.send_error(404)
            return
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(target.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _market(query) -> str:
    market = _one(query, "market", "spot")
    if market not in {"spot", "futures"}:
        raise ValueError("Рынок должен быть spot или futures")
    return market


def _symbol(query) -> str:
    symbol = _one(query, "symbol", "BTCUSDT").upper().replace("/", "")
    if not SYMBOL_PATTERN.fullmatch(symbol):
        raise ValueError("Символ должен состоять из 5–20 латинских букв и цифр")
    return symbol


def _one(query, name, default=None):
    values = query.get(name)
    if not values or values[0] == "":
        return default
    return values[0]


def main():
    start_paper()
    SCANNER.start()
    threading.Thread(target=lambda: corr_api.snapshot(force=True), daemon=True).start()
    threading.Thread(target=lambda: news_api.snapshot(force=True), daemon=True).start()
    server = ThreadingHTTPServer((HOST, PORT), ChartHandler)
    print(f"График: http://{HOST}:{PORT}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
