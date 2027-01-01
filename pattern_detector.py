
import pandas as pd


def find_swings(df, candles=3):
    """Find confirmed swing highs and lows using candle wicks."""
    highs = []
    lows = []

    for i in range(candles, len(df) - candles):
        high = float(df["high"].iloc[i])
        low = float(df["low"].iloc[i])

        if (
            high > df["high"].iloc[i-candles:i].max()
            and high > df["high"].iloc[i+1:i+candles+1].max()
        ):
            highs.append((i, high))

        if (
            low < df["low"].iloc[i-candles:i].min()
            and low < df["low"].iloc[i+1:i+candles+1].min()
        ):
            lows.append((i, low))

    return highs, lows


def crossed_above(previous, current, level):
    return previous <= level and current > level


def crossed_below(previous, current):
    return previous >= current


def detect_pattern(df):
    """
    Detect the R1 -> R2 -> R3 setup.

    Returns the completed setup when price touches final_support.
    """

    required = {
        "open", "high", "low", "close", "ema50", "ema200"
    }

    if not required.issubset(df.columns):
        return None

    df = df.copy().reset_index(drop=True)

    for column in required:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    df = df.dropna(subset=list(required)).reset_index(drop=True)

    if len(df) < 230:
        return None

    swing_highs, swing_lows = find_swings(df, candles=3)

    # Stage 1: Initial Golden Cross.
    for gc1 in range(1, len(df)):

        previous = df.iloc[gc1 - 1]
        current = df.iloc[gc1]

        if not (
            previous["ema50"] <= previous["ema200"]
            and current["ema50"] > current["ema200"]
        ):
            continue

        # Price must previously have been below both EMAs.
        before = df.iloc[:gc1]

        initial_condition = (
            (before["close"] < before["ema50"])
            & (before["close"] < before["ema200"])
            & (before["ema50"] < before["ema200"])
        ).any()

        if not initial_condition:
            continue

        # Stage 2: R1.
        r1_candidates = [
            (i, price) for i, price in swing_highs
            if i > gc1
        ]

        for r1_index, r1 in r1_candidates:

            # Find the first Death Cross after R1.
            death1 = None

            for i in range(r1_index + 1, len(df)):
                p = df.iloc[i - 1]
                c = df.iloc[i]

                if (
                    p["ema50"] >= p["ema200"]
                    and c["ema50"] < c["ema200"]
                ):
                    death1 = i
                    break

            if death1 is None:
                continue

            # Support formed during the first drop after R1.
            support_candidates = [
                (i, price) for i, price in swing_lows
                if r1_index < i < death1
            ]

            if not support_candidates:
                continue

            # Use the lowest confirmed support from that drop.
            support_index, final_support = min(
                support_candidates,
                key=lambda item: item[1]
            )

            # Stage 3: Price must close above R1.
            r1_breakout = None

            for i in range(death1 + 1, len(df)):
                if df["close"].iloc[i] > r1:
                    r1_breakout = i
                    break

            if r1_breakout is None:
                continue

            # R2 is the next confirmed swing high above R1.
            r2_candidates = [
                (i, price) for i, price in swing_highs
                if i > r1_breakout and price > r1
            ]

            if not r2_candidates:
                continue

            r2_index, r2 = r2_candidates[0]

            # Both EMAs must be above R1.
            ema_condition = (
                (df["ema50"].iloc[r1_breakout:r2_index + 1] > r1)
                & (df["ema200"].iloc[r1_breakout:r2_index + 1] > r1)
            ).any()

            if not ema_condition:
                continue

            # Stage 4: Retest of R1.
            retest_index = None

            for i in range(r2_index + 1, len(df)):
                candle = df.iloc[i]

                if candle["low"] <= r1 and candle["close"] >= r1:
                    retest_index = i
                    break

            if retest_index is None:
                continue

            # EMA50 must not Death Cross below EMA200 after retest.
            death_after_retest = False

            for i in range(retest_index + 1, len(df)):
                p = df.iloc[i - 1]
                c = df.iloc[i]

                if (
                    p["ema50"] >= p["ema200"]
                    and c["ema50"] < c["ema200"]
                ):
                    death_after_retest = True
                    break

            if death_after_retest:
                continue

            # Stage 5: Price closes above R2.
            r2_breakout = None

            for i in range(retest_index + 1, len(df)):
                if df["close"].iloc[i] > r2:
                    r2_breakout = i
                    break

            if r2_breakout is None:
                continue

            # R3 is the next confirmed swing high after R2 breakout.
            r3_candidates = [
                (i, price) for i, price in swing_highs
                if i > r2_breakout and price > r2
            ]

            if not r3_candidates:
                continue

            r3_index, r3 = r3_candidates[0]

            # Stage 6: Golden Cross after the R2 breakout.
            gc2 = None

            for i in range(r2_breakout + 1, len(df)):
                p = df.iloc[i - 1]
                c = df.iloc[i]

                if (
                    p["ema50"] <= p["ema200"]
                    and c["ema50"] > c["ema200"]
                ):
                    gc2 = i
                    break

            if gc2 is None or gc2 <= r3_index:
                continue

            # EMA50 must cross above R3.
            ema50_cross_r3 = None

            for i in range(gc2 + 1, len(df)):
                if crossed_above(
                    df["ema50"].iloc[i - 1],
                    df["ema50"].iloc[i],
                    r3
                ):
                    ema50_cross_r3 = i
                    break

            if ema50_cross_r3 is None:
                continue

            # EMA200 must not cross above R3.
            ema200_cross_r3 = any(
                crossed_above(
                    df["ema200"].iloc[i - 1],
                    df["ema200"].iloc[i],
                    r3
                )
                for i in range(r2_breakout + 1, len(df))
            )

            if ema200_cross_r3:
                continue

            # Stage 7: Final Death Cross while EMA50 remains above R1.
            final_death = None

            for i in range(ema50_cross_r3 + 1, len(df)):
                p = df.iloc[i - 1]
                c = df.iloc[i]

                if (
                    p["ema50"] >= p["ema200"]
                    and c["ema50"] < c["ema200"]
                    and c["ema50"] > r1
                ):
                    final_death = i
                    break

            if final_death is None:
                continue

            # Stage 8: Price must avoid touching either EMA
            # before reaching the final support.
            support_touch = None

            for i in range(final_death + 1, len(df)):
                candle = df.iloc[i]

                # Exact support-level touch using candle range.
                touched_support = (
                    candle["low"] <= final_support <= candle["high"]
                )

                if touched_support:
                    support_touch = i
                    break

                # Reject the setup if either EMA is touched first.
                touched_ema50 = (
                    candle["low"] <= candle["ema50"] <= candle["high"]
                )

                touched_ema200 = (
                    candle["low"] <= candle["ema200"] <= candle["high"]
                )

                if touched_ema50 or touched_ema200:
                    break

            if support_touch is None:
                continue

            return {
                "r1": r1,
                "r2": r2,
                "r3": r3,
                "final_support": final_support,
                "r1_index": r1_index,
                "r2_index": r2_index,
                "r3_index": r3_index,
                "support_index": support_index,
                "final_death_cross_index": final_death,
                "support_touch_index": support_touch,
                "alert_triggered": True
            }

    return None
