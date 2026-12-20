from threading import Event, Thread
import unittest
from unittest.mock import Mock
from xml.etree import ElementTree as ET

from bot.news import _item, public_news_url
from bot.server import CoinRequestCache


class FeedTests(unittest.TestCase):
    def test_only_absolute_normal_web_links_are_accepted(self):
        for url in ("https://example.org/news?symbol=BTC", "http://example.org/market"):
            self.assertTrue(public_news_url(url))
        for url in ("", "/news", "//example.org/news", "ftp://example.org/news",
                    "https://", "https://user@example.org/news", "https://example.org/ news"):
            self.assertFalse(public_news_url(url))

    def test_feed_filters_links_before_serialization(self):
        source = {"id": "sample", "name": "Sample"}
        good = ET.fromstring("<item><title>News</title><link>https://example.org/a</link></item>")
        bad = ET.fromstring("<item><title>News</title><link>../relative</link></item>")
        self.assertEqual(_item(good, source, rss=True)["url"], "https://example.org/a")
        self.assertIsNone(_item(bad, source, rss=True))


class CoinCacheTests(unittest.TestCase):
    def test_expiry_capacity_and_throttle(self):
        now = [0]
        cache = CoinRequestCache(ttl=5, capacity=1, interval=2, clock=lambda: now[0])
        analyze = Mock(side_effect=lambda s: {"symbol": s})
        self.assertEqual(cache.get("BTCUSDT", analyze), {"symbol": "BTCUSDT"})
        self.assertEqual(cache.get("BTCUSDT", analyze), {"symbol": "BTCUSDT"})
        self.assertIsNone(cache.get("ETHUSDT", analyze))
        now[0] = 3
        self.assertEqual(cache.get("ETHUSDT", analyze), {"symbol": "ETHUSDT"})
        self.assertEqual(list(cache.items), ["ETHUSDT"])
        now[0] = 9
        self.assertEqual(cache.get("ETHUSDT", analyze), {"symbol": "ETHUSDT"})
        self.assertEqual(analyze.call_count, 3)

    def test_only_one_expensive_fallback_in_flight(self):
        started, release = Event(), Event()
        cache = CoinRequestCache(interval=0)
        def analyze(symbol):
            started.set()
            release.wait(2)
            return {"symbol": symbol}
        worker = Thread(target=cache.get, args=("BTCUSDT", analyze))
        worker.start()
        try:
            self.assertTrue(started.wait(2))
            self.assertIsNone(cache.get("ETHUSDT", analyze))
        finally:
            release.set()
            worker.join(timeout=2)
        self.assertFalse(worker.is_alive())
