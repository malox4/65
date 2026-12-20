from unittest import TestCase
from unittest.mock import patch

from bot import paper


class HealthTests(TestCase):
    def test_cycle_heartbeat_distinguishes_completed_and_failed(self):
        start = "2026-12-20T15:00:00+00:00"
        failed_at = "2026-12-20T15:00:15+00:00"
        with patch.dict(paper._status, {"cycle_errors": 0}), patch.object(
            paper, "_now", side_effect=[start, start, failed_at]
        ), patch.object(paper, "_step", side_effect=[None, ValueError("bad data")]):
            paper.step()
            paper.step()
            self.assertEqual(paper._status["cycle_last_completed"], start)
            self.assertEqual(paper._status["cycle_last_started"], failed_at)
            self.assertEqual(paper._status["cycle_errors"], 1)

    def test_bad_market_data_count_is_separate(self):
        with patch.dict(paper._status, {"cycle_errors": 0, "market_data_errors": 0}):
            paper._record_market_data_error()
            self.assertEqual(paper._status["market_data_errors"], 1)
            self.assertEqual(paper._status["cycle_errors"], 0)
