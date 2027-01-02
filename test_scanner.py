
import pandas as pd
import numpy as np

from scanner import (
    add_indicators,
    confirmed_swings,
    detect_completed_setup,
)


def test_indicators():
    df = pd.DataFrame({
        "close": np.linspace(100, 200, 300),
        "high": np.linspace(102, 202, 300),
        "low": np.linspace(98, 198, 300),
        "timestamp": range(300),
    })

    result = add_indicators(df)

    assert "ema50" in result.columns
    assert "ema200" in result.columns
    assert "cross_up" in result.columns
    assert "cross_down" in result.columns

    assert not result["ema50"].isna().any()
    assert not result["ema200"].isna().any()

    print("PASS: EMA indicators")


def test_swings():
    df = pd.DataFrame({
        "high": [1, 2, 3, 8, 3, 2, 1],
        "low": [7, 6, 5, 4, 5, 6, 7],
    })

    highs, lows = confirmed_swings(df, left=2, right=2)

    assert 3 in highs
    assert 3 in lows

    print("PASS: Confirmed swing detection")


def test_insufficient_data():
    df = pd.DataFrame({
        "timestamp": range(100),
        "open": np.ones(100),
        "high": np.ones(100) * 2,
        "low": np.ones(100) * 0.5,
        "close": np.ones(100),
        "volume": np.ones(100),
    })

    signal = detect_completed_setup(
        df,
        "BTC/USDT:USDT",
        "1h",
    )

    assert signal is None

    print("PASS: Insufficient candle protection")


if __name__ == "__main__":
    test_indicators()
    test_swings()
    test_insufficient_data()

    print("\nALL TESTS PASSED")
