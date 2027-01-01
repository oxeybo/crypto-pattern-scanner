
import pandas as pd


def find_swings(df, candles=3):
    highs, lows = [], []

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


def is_golden_cross(df, i):
    return (
        df["ema50"].iloc[i-1] <= df["ema200"].iloc[i-1]
        and df["ema50"].iloc[i] > df["ema200"].iloc[i]
    )


def is_death_cross(df, i):
    return (
        df["ema50"].iloc[i-1] >= df["ema200"].iloc[i-1]
        and df["ema50"].iloc[i] < df["ema200"].iloc[i]
    )


def detect_pattern(df):

    required = [
        "open", "high", "low", "close",
        "ema50", "ema200"
    ]

    if not set(required).issubset(df.columns):
        return None

    df = df.copy().reset_index(drop=True)

    for col in required:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df = df.dropna(subset=required).reset_index(drop=True)

    if len(df) < 230:
        return None

    swing_highs, swing_lows = find_swings(df, 3)

    for gc1 in range(1, len(df)):

        if not is_golden_cross(df, gc1):
            continue

        before = df.iloc[:gc1]

        previous_bearish_condition = (
            (before["close"] < before["ema50"])
            & (before["close"] < before["ema200"])
            & (before["ema50"] < before["ema200"])
        ).any()

        if not previous_bearish_condition:
            continue

        # R1
        r1_options = [
            item for item in swing_highs
            if item[0] > gc1
        ]

        for r1_index, r1 in r1_options:

            # First Death Cross
            death1 = next(
                (
                    i for i in range(r1_index + 1, len(df))
                    if is_death_cross(df, i)
                ),
                None
            )

            if death1 is None:
                continue

            # Final Support
            support_options = [
                item for item in swing_lows
                if r1_index < item[0] < death1
            ]

            if not support_options:
                continue

            support_index, final_support = min(
                support_options,
                key=lambda item: item[1]
            )

            # First breakout above R1
            breakout1 = next(
                (
                    i for i in range(death1 + 1, len(df))
                    if df["close"].iloc[i] > r1
                ),
                None
            )

            if breakout1 is None:
                continue

            # R2
            r2_options = [
                item for item in swing_highs
                if item[0] > breakout1 and item[1] > r1
            ]

            if not r2_options:
                continue

            r2_index, r2 = r2_options[0]

            ema_above_r1 = (
                (df["ema50"].iloc[breakout1:r2_index+1] > r1)
                & (df["ema200"].iloc[breakout1:r2_index+1] > r1)
            ).any()

            if not ema_above_r1:
                continue

            # R1 retest
            retest = next(
                (
                    i for i in range(r2_index + 1, len(df))
                    if (
                        df["low"].iloc[i] <= r1
                        and df["close"].iloc[i] >= r1
                    )
                ),
                None
            )

            if retest is None:
                continue

            # Reject if another Death Cross occurs after retest
            if any(
                is_death_cross(df, i)
                for i in range(retest + 1, len(df))
            ):
                continue

            # Second breakout above R2
            breakout2 = next(
                (
                    i for i in range(retest + 1, len(df))
                    if df["close"].iloc[i] > r2
                ),
                None
            )

            if breakout2 is None:
                continue

            # R3
            r3_options = [
                item for item in swing_highs
                if item[0] > breakout2 and item[1] > r2
            ]

            if not r3_options:
                continue

            r3_index, r3 = r3_options[0]

            # Second Golden Cross
            gc2 = next(
                (
                    i for i in range(breakout2 + 1, len(df))
                    if is_golden_cross(df, i)
                ),
                None
            )

            if gc2 is None or gc2 <= r3_index:
                continue

            # EMA50 crosses above R3
            ema50_cross_r3 = next(
                (
                    i for i in range(gc2 + 1, len(df))
                    if (
                        df["ema50"].iloc[i-1] <= r3
                        and df["ema50"].iloc[i] > r3
                    )
                ),
                None
            )

            if ema50_cross_r3 is None:
                continue

            # EMA200 must not cross above R3
            ema200_cross_r3 = any(
                (
                    df["ema200"].iloc[i-1] <= r3
                    and df["ema200"].iloc[i] > r3
                )
                for i in range(breakout2 + 1, len(df))
            )

            if ema200_cross_r3:
                continue

            # Final Death Cross
            final_death = next(
                (
                    i for i in range(ema50_cross_r3 + 1, len(df))
                    if (
                        is_death_cross(df, i)
                        and df["ema50"].iloc[i] > r1
                    )
                ),
                None
            )

            if final_death is None:
                continue

            # Setup found.
            # Main.py will monitor what happens after this
            # Final Death Cross:
            # 1. EMA50 or EMA200 touch = invalidate setup.
            # 2. Final Support proximity = trigger alert.

            return {
                "r1": float(r1),
                "r2": float(r2),
                "r3": float(r3),
                "final_support": float(final_support),

                "r1_index": r1_index,
                "r2_index": r2_index,
                "r3_index": r3_index,
                "support_index": support_index,

                "final_death_cross_index": final_death,
                "alert_triggered": False
            }

    return None
