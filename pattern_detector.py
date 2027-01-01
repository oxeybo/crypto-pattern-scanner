
import pandas as pd


def find_swings(df, candles=3):
    """
    Identify confirmed swing highs and lows using candle wicks.
    """
    highs = []
    lows = []

    for i in range(candles, len(df) - candles):
        high = df["high"].iloc[i]
        low = df["low"].iloc[i]

        left_highs = df["high"].iloc[i-candles:i]
        right_highs = df["high"].iloc[i+1:i+candles+1]

        left_lows = df["low"].iloc[i-candles:i]
        right_lows = df["low"].iloc[i+1:i+candles+1]

        if high > left_highs.max() and high > right_highs.max():
            highs.append((i, float(high)))

        if low < left_lows.min() and low < right_lows.min():
            lows.append((i, float(low)))

    return highs, lows


def detect_pattern(df):
    """
    Detect the user's multi-stage EMA and resistance pattern.

    Breakouts and retests require candle-close confirmation.
    Swing levels use candle wicks.

    Returns a pattern dictionary when a complete setup is detected.
    """

    required = {
        "open", "high", "low", "close", "ema50", "ema200"
    }

    if not required.issubset(df.columns):
        return None

    if len(df) < 220:
        return None

    df = df.reset_index(drop=True).copy()

    swings_high, swings_low = find_swings(df, candles=3)

    if len(swings_high) < 3 or len(swings_low) < 2:
        return None

    # Find the first Golden Cross.
    golden_crosses = []

    for i in range(1, len(df)):
        previous = df.iloc[i - 1]
        current = df.iloc[i]

        if (
            previous["ema50"] <= previous["ema200"]
            and current["ema50"] > current["ema200"]
        ):
            golden_crosses.append(i)

    if not golden_crosses:
        return None

    for first_cross in golden_crosses:

        # Initial price position before the first Golden Cross.
        before = df.iloc[:first_cross]

        if before.empty:
            continue

        if not (
            (before["close"] < before["ema50"])
            & (before["close"] < before["ema200"])
            & (before["ema50"] < before["ema200"])
        ).any():
            continue

        # R1: first confirmed swing high after the initial Golden Cross.
        r1_candidates = [
            (i, price) for i, price in swings_high
            if i > first_cross
        ]

        if not r1_candidates:
            continue

        r1_index, r1 = r1_candidates[0]

        # Find a Death Cross after R1.
        death_cross = None

        for i in range(r1_index + 1, len(df)):
            previous = df.iloc[i - 1]
            current = df.iloc[i]

            if (
                previous["ema50"] >= previous["ema200"]
                and current["ema50"] < current["ema200"]
            ):
                death_cross = i
                break

        if death_cross is None:
            continue

        # Support formed during the drop after R1.
        support_candidates = [
            (i, price) for i, price in swings_low
            if r1_index < i < death_cross
        ]

        if not support_candidates:
            continue

        support_index, final_support = min(
            support_candidates, key=lambda item: item[1]
        )

        # R2: a later swing high established after closing above R1.
        r2_breakout = None

        for i in range(death_cross + 1, len(df)):
            if df["close"].iloc[i] > r1:
                r2_breakout = i
                break

        if r2_breakout is None:
            continue

        r2_candidates = [
            (i, price) for i, price in swings_high
            if i > r2_breakout and price > r1
        ]

        if not r2_candidates:
            continue

        r2_index, r2 = r2_candidates[0]

        # Both EMAs must cross above R1.
        both_emas_above_r1 = (
            (df["ema50"].iloc[r2_breakout:r2_index + 1] > r1)
            & (df["ema200"].iloc[r2_breakout:r2_index + 1] > r1)
        ).any()

        if not both_emas_above_r1:
            continue

        # R1 retest: touch the level, then close at or above it.
        retest_index = None

        for i in range(r2_index + 1, len(df)):
            candle = df.iloc[i]

            if candle["low"] <= r1 and candle["close"] >= r1:
                retest_index = i
                break

        if retest_index is None:
            continue

        # EMA50 must not Death Cross below EMA200 after retest.
        after_retest = df.iloc[retest_index:]

        if (
            after_retest["ema50"] < after_retest["ema200"]
        ).any():
            continue

        # R3: price breaks above R2 with a candle close.
        r3_breakout = None

        for i in range(r2_index + 1, len(df)):
            if df["close"].iloc[i] > r2:
                r3_breakout = i
                break

        if r3_breakout is None:
            continue

        # Find Golden Cross after the R3 breakout.
        r3_golden_cross = None

        for i in range(max(r3_breakout, 1), len(df)):
            previous = df.iloc[i - 1]
            current = df.iloc[i]

            if (
                previous["ema50"] <= previous["ema200"]
                and current["ema50"] > current["ema200"]
            ):
                r3_golden_cross = i
                break

        if r3_golden_cross is None:
            continue

        # EMA50 must cross above R3, but EMA200 must not.
        ema50_above_r3 = (
            df["ema50"].iloc[r3_golden_cross:] > r2
        ).any()

        ema200_above_r3 = (
            df["ema200"].iloc[r3_golden_cross:] > r2
        ).any()

        if not ema50_above_r3 or ema200_above_r3:
            continue

        # Final Death Cross must occur while EMA50 is above R1.
        final_death_cross = None

        for i in range(r3_golden_cross + 1, len(df)):
            previous = df.iloc[i - 1]
            current = df.iloc[i]

            if (
                previous["ema50"] >= previous["ema200"]
                and current["ema50"] < current["ema200"]
                and current["ema50"] > r1
            ):
                final_death_cross = i
                break

        if final_death_cross is None:
            continue

        # After final Death Cross, price must not touch either EMA.
        untouched = True

        for i in range(final_death_cross + 1, len(df)):
            candle = df.iloc[i]

            if (
                candle["low"] <= candle["ema50"] <= candle["high"]
                or candle["low"] <= candle["ema200"] <= candle["high"]
            ):
                untouched = False
                break

        if not untouched:
            continue

        return {
            "r1": r1,
            "r2": r2,
            "r3": r2,
            "final_support": final_support,
            "r1_index": r1_index,
            "r2_index": r2_index,
            "r3_breakout_index": r3_breakout,
            "final_death_cross_index": final_death_cross,
            "support_index": support_index,
            "final_support_touched": False
        }

    return None
