import unittest
import pandas as pd
from scanner import add_indicators, confirmed_swings, detect_completed_setup


class StrategyTests(unittest.TestCase):
    def test_ema_columns_are_created(self):
        df = pd.DataFrame({"close": [float(x) for x in range(1, 301)]})
        out = add_indicators(df)
        self.assertIn("ema50", out.columns)
        self.assertIn("ema200", out.columns)
        self.assertTrue(out["ema50"].notna().all())
        self.assertTrue(out["ema200"].notna().all())

    def test_three_left_three_right_swing_low(self):
        lows = [10, 9, 8, 7, 9, 10, 11, 10, 9]
        highs = [20, 21, 22, 23, 22, 21, 20, 21, 22]
        df = pd.DataFrame({"low": lows, "high": highs})
        swing_highs, swing_lows = confirmed_swings(df, 3, 3)
        self.assertIn(3, swing_lows)

    def test_insufficient_history_returns_none(self):
        df = pd.DataFrame({
            "timestamp": range(100),
            "open": [10.0] * 100,
            "high": [11.0] * 100,
            "low": [9.0] * 100,
            "close": [10.0] * 100,
            "volume": [1.0] * 100,
        })
        self.assertIsNone(detect_completed_setup(df, "TEST/USDT:USDT", "1h"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
