import math
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from strategy import (Account, MAX_GROSS, MAX_ORDER, MAX_SINGLE, STOP_PCT,
                      order_intents, realised_vol_daily, target_weights,
                      trend_signal, trend_weight)


def series(rate):
    return [100 * (1 + rate) ** i for i in range(240)]


UP, DOWN, FLAT = series(.001), series(-.001), [100.0] * 240


class StrategyTests(unittest.TestCase):
    def account(self, **kwargs):
        values = dict(equity=100_000, day_open_equity=100_000)
        values.update(kwargs)
        return Account(**values)

    def test_trend_and_history_floor(self):
        self.assertEqual(trend_weight(UP), 1.0)
        self.assertEqual(trend_weight(DOWN), 0.0)
        self.assertEqual(trend_weight(FLAT), 0.5)
        self.assertEqual(trend_weight(UP[:50]), 0.0)

    def test_hysteresis_retains_regime_inside_band(self):
        self.assertEqual(trend_signal(FLAT, previous=1), 1.0)
        self.assertEqual(trend_signal(FLAT, previous=0), 0.0)
        self.assertEqual(trend_signal(UP, previous=0), 1.0)
        self.assertEqual(trend_signal(DOWN, previous=1), 0.0)

    def test_gross_and_single_caps(self):
        targets = target_weights({s: UP for s in ("BTC", "ETH", "SOL")}, self.account())
        self.assertLessEqual(sum(targets.values()), MAX_GROSS + 1e-12)
        self.assertTrue(all(0 <= w <= MAX_SINGLE for w in targets.values()))

    def test_volatility_halves_target(self):
        volatile = [100 * math.exp(.001 * i + .02 * math.sin(i * 1.7)) for i in range(240)]
        self.assertGreater(realised_vol_daily(volatile), .035)
        calm = target_weights({"BTC": UP}, self.account())["BTC"]
        reduced = target_weights({"BTC": volatile}, self.account())["BTC"]
        self.assertAlmostEqual(reduced, calm / 2)

    def test_daily_brake_and_stop(self):
        self.assertTrue(all(w == 0 for w in target_weights({s: UP for s in ("BTC", "ETH", "SOL")}, self.account(equity=98_000)).values()))
        a = self.account(positions={"BTC": .3}, avg_cost={"BTC": UP[-1] / (1 - STOP_PCT)})
        self.assertEqual(target_weights({"BTC": UP}, a)["BTC"], 0)

    def test_order_size_splitting_and_no_fake_pacing(self):
        intents = order_intents({"BTC": .45}, self.account())
        self.assertAlmostEqual(sum(d for _, d in intents), .4)
        self.assertTrue(all(abs(d) <= MAX_ORDER + 1e-12 for _, d in intents))
        self.assertEqual(order_intents({"BTC": .01}, self.account(fills=0)), [])
        self.assertEqual(order_intents({"BTC": 0}, self.account(fills=0)), [])

    def test_full_exposure_rebalance_has_14_order_opportunities(self):
        intents = order_intents({"BTC": .2666667, "ETH": .2666667, "SOL": .2666666}, self.account())
        self.assertGreaterEqual(len(intents), 14)
        self.assertAlmostEqual(sum(delta for _, delta in intents), .8)

    def test_pure_repeatable(self):
        hist, account = {s: UP for s in ("BTC", "ETH", "SOL")}, self.account()
        self.assertEqual(target_weights(hist, account), target_weights(hist, account))


if __name__ == "__main__":
    unittest.main()
