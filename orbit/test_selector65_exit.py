from datetime import datetime, timedelta, timezone
from unittest import TestCase, main

from orbit.selector65_exit import simulate_stall_exit


BASE = dict(entry_price=100., direction=1, stop_price=99., target_price=103.)
FLAT = (100., 100.08, 99.96, 100.02)
SHORT = dict(entry_price=100., direction=-1, stop_price=101., target_price=97.)


def simulate(bars, params=BASE, **changes):
    return simulate_stall_exit(bars, **(params | changes))


class StallExitTest(TestCase):
    def test_stall_is_based_on_closed_range_and_exits_next_open(self):
        x = simulate([FLAT] * 30 + [(99.91, 102., 98., 101.)])
        self.assertEqual((x["status"], x["reason"], x["signal_i"], x["exit_i"], x["exit_at"]),
                         ("CLOSED", "STALLED", 29, 30, "OPEN"))
        self.assertEqual(x["trigger"]["window_minutes"], 30)
        self.assertAlmostEqual(x["exit_price"], 99.91)
        self.assertAlmostEqual(x["net"], -.0031)
        # A later stop wick cannot replace a scheduled next-open exit.
        self.assertEqual(x, simulate([FLAT] * 30 + [(99.91, 102., 98., 101.), (101., 103., 100., 102.)]))

    def test_open_jump_through_resting_stop_wins_over_stall(self):
        x = simulate([FLAT] * 30 + [(98.9, 101., 98.8, 100.)])
        self.assertEqual((x["reason"], x["signal_i"], x["exit_i"], x["exit_at"]),
                         ("SL", 29, 30, "OPEN"))
        self.assertAlmostEqual(x["net"], -.0132)

    def test_open_jump_over_target_earns_only_limit_price(self):
        x = simulate([FLAT] * 30 + [(104., 106., 98., 99.)])
        self.assertEqual((x["reason"], x["exit_at"], x["exit_price"]), ("TP3", "OPEN", 103.))
        self.assertAlmostEqual(x["net"], .0278)

    def test_end_is_censored_not_last_close_exit(self):
        x = simulate([FLAT] * 29)
        self.assertEqual((x["status"], x["pending_reason"], x["net"]), ("RIGHT_CENSORED", None, None))
        x = simulate([FLAT] * 30)
        self.assertEqual((x["status"], x["pending_reason"], x["net"]), ("RIGHT_CENSORED", "STALLED", None))
        self.assertAlmostEqual(x["unrealized_net_at_last_close"], -.002)
        self.assertEqual(x["signal_i"], 29)
        self.assertIsNone(x["exit_i"])
        self.assertIsNone(simulate([])["unrealized_net_at_last_close"])

    def test_moving_trade_is_not_closed_by_30_minute_timer(self):
        rising = [(100. + .011*i, 100.02 + .011*i, 99.99 + .011*i, 100.01 + .011*i)
                  for i in range(40)]
        # Range stays <.5R but progress stays >.20R. No early exit.
        self.assertIsNone(simulate(rising)["pending_reason"])
        x = simulate(rising + [(100.44, 103.1, 100.42, 102.8)])
        self.assertEqual((x["reason"], x["exit_i"]), ("TP3", 40))
        self.assertEqual(simulate([FLAT] * 70, stall_window=None)["status"], "RIGHT_CENSORED")

    def test_wide_range_without_price_progress_is_not_sideways_trigger(self):
        wide = (100., 100.82, 99.28, 100.01)
        x = simulate([wide] * 35)
        self.assertIsNone(x["pending_reason"])

    def test_structure_triggers_on_close_not_wick_and_short_sign_is_correct(self):
        data = [(100., 100.48, 99.78, 100.15),   # wick exceeds 100.4; no close trigger
                (100.15, 100.51, 100., 100.41), # close beyond planned invalidation
                (100.31, 101.07, 100.02, 100.9)]
        x = simulate(data, SHORT, invalidation_price=100.4)
        self.assertEqual((x["reason"], x["signal_i"], x["exit_i"], x["exit_at"]),
                         ("INVALIDATED", 1, 2, "OPEN"))
        self.assertAlmostEqual(x["exit_price"], 100.31)
        self.assertAlmostEqual(x["net"], -.0053)

    def test_stop_first_when_intraminute_order_unknown_for_both_sides(self):
        for params in (BASE, SHORT):
            x = simulate([(100., 104., 96., 100.)], params)
            self.assertEqual((x["reason"], x["exit_at"], x["exit_price"]),
                             ("SL", "WITHIN_BAR", params["stop_price"]))
            self.assertAlmostEqual(x["net"], -.0122)
            self.assertAlmostEqual(x["net_r"], -1)

    def test_fee_break_even_applies_after_close_and_gaps_can_lose(self):
        up = (100., 101.2, 99.8, 101.05)
        x = simulate([up, (101.05, 101.1, 100.17, 100.25)], break_even_after_r=1.)
        self.assertEqual((x["reason"], x["break_even_armed_i"], x["exit_i"], x["exit_at"]),
                         ("FEE_BE_STOP", 0, 1, "WITHIN_BAR"))
        self.assertAlmostEqual(x["fee_break_even"], 100.22)
        self.assertEqual(x["net"], 0.)
        x = simulate([up, (99.95, 101.1, 99.4, 100.2)], break_even_after_r=1.)
        self.assertEqual((x["reason"], x["exit_at"], x["exit_price"]), ("FEE_BE_STOP", "OPEN", 99.95))
        self.assertAlmostEqual(x["net"], -.0027)
        x = simulate([(100., 100.2, 98.75, 98.9), (98.9, 99.8, 98.7, 99.65)],
                     SHORT, break_even_after_r=1.)
        self.assertEqual(x["reason"], "FEE_BE_STOP")
        self.assertAlmostEqual(x["exit_price"], 99.78)
        self.assertEqual(x["net"], 0.)
        x = simulate([(100., 101.2, 99.5, 100.2), (100.2, 100.8, 99.1, 100.1)], break_even_after_r=1.)
        self.assertIsNone(x["break_even_armed_i"])

    def test_intrabar_entry_once_confirmed_does_not_use_pre_fill_open_or_tp(self):
        x = simulate([(98.5, 103.2, 98.4, 101.)], entry_at_open=False)
        self.assertEqual((x["reason"], x["exit_at"], x["exit_price"]), ("SL", "WITHIN_BAR", 99.))
        x = simulate([(100.8, 103.2, 99.5, 100.)] + [FLAT] * 29, entry_at_open=False)
        self.assertEqual((x["status"], x["pending_reason"]), ("RIGHT_CENSORED", None))
        x = simulate([(100.8, 103.2, 99.5, 100.)] + [FLAT] * 31, entry_at_open=False)
        self.assertEqual((x["reason"], x["signal_i"], x["exit_i"]), ("STALLED", 30, 31))

    def test_inputs_fail_on_gap_invalid_ohlc_or_bad_plan(self):
        start = datetime(2026, 12, 19, tzinfo=timezone.utc)
        with self.assertRaisesRegex(ValueError, "Missing, duplicate"):
            simulate([FLAT] * 2, timestamps=[start, start + timedelta(minutes=2)])
        with self.assertRaisesRegex(ValueError, "one timestamp"):
            simulate([FLAT] * 2, timestamps=[start])
        with self.assertRaisesRegex(ValueError, "Invalid minute OHLC"):
            simulate([(100., 99.99, 99.78, 100.)])
        with self.assertRaisesRegex(ValueError, "strictly between"):
            simulate([FLAT], invalidation_price=98.)
        with self.assertRaisesRegex(ValueError, "match the first minute"):
            simulate([FLAT], entry_price=100.01)


if __name__ == "__main__":
    main()
