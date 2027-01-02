
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
import pandas as pd
import numpy as np


@dataclass
class Signal:
    symbol: str
    timeframe: str
    support: float
    touch_price: float
    setup_key: str
    stage: str
    details: dict


SWING_LEFT = 3
SWING_RIGHT = 3
EMA50_MAX_PENETRATION = 0.1


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:

    out = df.copy()

    out["ema50"] = out["close"].ewm(
        span=50, adjust=False
    ).mean()

    out["ema200"] = out["close"].ewm(
        span=200, adjust=False
    ).mean()

    out["cross_up"] = (
        (out["ema50"].shift(1) <= out["ema200"].shift(1))
        & (out["ema50"] > out["ema200"])
    )

    out["cross_down"] = (
        (out["ema50"].shift(1) >= out["ema200"].shift(1))
        & (out["ema50"] < out["ema200"])
    )

    return out


def confirmed_swings(
    df: pd.DataFrame,
    left: int = SWING_LEFT,
    right: int = SWING_RIGHT,
):

    highs, lows = [], []

    h = df["high"].to_numpy()
    l = df["low"].to_numpy()

    for i in range(left, len(df) - right):

        high_window = h[i-left:i+right+1]
        low_window = l[i-left:i+right+1]

        if (
            h[i] >= np.max(high_window)
            and np.count_nonzero(h[i] == high_window) == 1
        ):
            highs.append(i)

        if (
            l[i] <= np.min(low_window)
            and np.count_nonzero(l[i] == low_window) == 1
        ):
            lows.append(i)

    return highs, lows


def _first_index(values, start, end=None):

    stop = len(values) if end is None else min(
        end, len(values)
    )

    for i in range(max(0, start), stop):

        if bool(values.iloc[i]):
            return i

    return None


def detect_completed_setup(
    df: pd.DataFrame,
    symbol: str,
    timeframe: str,
    excluded_setup_keys=None,
) -> Optional[Signal]:

    """
    Detects the complete bullish-recovery / bearish-pullback
    sequence followed by a downward touch of saved support.

    Original strategy conditions are preserved.

    Improvements:
    - Checks newer Golden Cross setups first.
    - Uses swing confirmation indices for sequencing.
    - Can skip previously alerted setup keys.
    - Does not use unfinished candles supplied by main.py.
    """

    if df is None or len(df) < 260:
        return None

    required = {
        "timestamp", "open", "high",
        "low", "close", "volume"
    }

    if not required.issubset(df.columns):
        return None

    d = df.reset_index(drop=True).copy()

    numeric_columns = [
        "open", "high", "low", "close", "volume"
    ]

    for column in numeric_columns:

        d[column] = pd.to_numeric(
            d[column], errors="coerce"
        )

    d = d.dropna(
        subset=numeric_columns
    ).reset_index(drop=True)

    if len(d) < 260:
        return None

    d = add_indicators(d)

    if not np.isfinite(
        d[["ema50", "ema200"]].to_numpy()
    ).all():
        return None

    swing_highs, swing_lows = confirmed_swings(d)

    # A swing at index i becomes confirmed at i + 3.
    high_events = [
        (i, i + SWING_RIGHT)
        for i in swing_highs
    ]

    low_events = [
        (i, i + SWING_RIGHT)
        for i in swing_lows
    ]

    excluded = set(excluded_setup_keys or [])

    bearish = (
        (d["close"] < d["ema50"])
        & (d["close"] < d["ema200"])
        & (d["ema50"] < d["ema200"])
    )

    bearish_indices = [
        i for i in range(200, len(d))
        if bool(bearish.iloc[i])
    ]

    golden_indices = [
        i for i in range(1, len(d))
        if bool(d["cross_up"].iloc[i])
    ]

    # Search newest Golden Cross setups first.
    for golden in reversed(golden_indices):

        # Initial bearish structure must precede Golden Cross.
        previous_bearish = [
            i for i in bearish_indices
            if i < golden
        ]

        if not previous_bearish:
            continue

        initial_bear = previous_bearish[-1]

        # First subsequent Death Cross.
        first_death = _first_index(
            d["cross_down"],
            golden + 1
        )

        if first_death is None:
            continue

        # Save the lowest confirmed swing-low support
        # between Golden Cross and first Death Cross.
        support_swings = [
            (pivot, confirmed)
            for pivot, confirmed in low_events
            if golden < pivot
            and confirmed < first_death
        ]

        if not support_swings:
            continue

        support_idx, support_confirmed = min(
            support_swings,
            key=lambda item: float(
                d.loc[item[0], "low"]
            )
        )

        support = float(
            d.loc[support_idx, "low"]
        )

        # R1: First confirmed swing high.
        r1_candidates = [
            (pivot, confirmed)
            for pivot, confirmed in high_events
            if golden < pivot
            and confirmed < first_death
        ]

        if not r1_candidates:
            continue

        r1_idx, r1_confirmed = r1_candidates[0]

        r1 = float(d.loc[r1_idx, "high"])

        # R1 breakout after first Death Cross.
        breakout = None

        for i in range(first_death + 1, len(d)):

            row = d.loc[i]

            if (
                row["close"] > r1
                and row["ema50"] > r1
                and row["ema200"] > r1
            ):
                breakout = i
                break

        if breakout is None:
            continue

        # R1 retest.
        retest = None

        for i in range(breakout + 1, len(d)):

            row = d.loc[i]

            if (
                row["low"] <= r1
                and row["close"] >= r1
                and row["ema50"] > row["ema200"]
            ):
                retest = i
                break

        if retest is None:
            continue

        # R2 and R3 must be confirmed after retest.
        later_highs = [
            (pivot, confirmed)
            for pivot, confirmed in high_events
            if confirmed > retest
        ]

        if len(later_highs) < 2:
            continue

        (r2_idx, r2_confirmed) = later_highs[0]
        (r3_idx, r3_confirmed) = later_highs[1]

        r2 = float(d.loc[r2_idx, "high"])
        r3 = float(d.loc[r3_idx, "high"])

        if not (r2 > r1 and r3 > r2):
            continue

        # Price must close above R2.
        r2_break = None

        for i in range(
            retest + 1,
            r3_idx + 1
        ):

            if d.loc[i, "close"] > r2:
                r2_break = i
                break

        if r2_break is None:
            continue

        # EMA50 crosses above R3 while EMA200 remains below.
        ema50_cross_r3 = None

        start = max(
            r2_break + 1,
            r3_confirmed
        )

        for i in range(start, len(d)):

            prev = d.loc[i - 1]
            row = d.loc[i]

            crossed = (
                prev["ema50"] <= r3
                and row["ema50"] > r3
            )

            if (
                crossed
                and row["ema200"] <= r3
                and row["ema50"] > r1
            ):
                ema50_cross_r3 = i
                break

        if ema50_cross_r3 is None:
            continue

        # Final Death Cross.
        final_death = _first_index(
            d["cross_down"],
            ema50_cross_r3 + 1
        )

        if final_death is None:
            continue

        # Validate conditions after final Death Cross.
        for i in range(final_death + 1, len(d)):

            row = d.loc[i]

            low = float(row["low"])
            high = float(row["high"])

            ema50 = float(row["ema50"])
            ema200 = float(row["ema200"])

            # Any EMA200 touch invalidates setup.
            if low <= ema200 <= high:
                break

            # EMA50 maximum penetration: 0.1%.
            if low <= ema50:

                penetration = (
                    (ema50 - low) / ema50
                ) * 100

                if penetration > EMA50_MAX_PENETRATION:
                    break

            # Alert when price descends and touches support.
            if (
                low <= support
                and float(d.loc[i - 1, "close"]) > support
            ):

                support_time = str(
                    d.loc[support_idx, "timestamp"]
                )

                setup_key = (
                    f"{symbol}|{timeframe}|"
                    f"{support_time}|{support:.12g}"
                )

                if setup_key in excluded:
                    break

                return Signal(
                    symbol=symbol,
                    timeframe=timeframe,
                    support=support,
                    touch_price=low,
                    setup_key=setup_key,
                    stage="FINAL_SUPPORT_TOUCHED",
                    details={
                        "initial_bearish_index": initial_bear,
                        "golden_cross_index": golden,
                        "first_death_cross_index": first_death,
                        "support_swing_index": support_idx,
                        "support_confirmation_index": support_confirmed,
                        "r1": r1,
                        "r2": r2,
                        "r3": r3,
                        "r1_breakout_index": breakout,
                        "r1_retest_index": retest,
                        "r2_breakout_index": r2_break,
                        "r2_confirmation_index": r2_confirmed,
                        "r3_confirmation_index": r3_confirmed,
                        "ema50_above_r3_index": ema50_cross_r3,
                        "final_death_cross_index": final_death,
                        "touch_index": i,
                    },
                )

            # Support touch already happened, but this
            # candidate did not produce a new alert.
            # Continue to older/newer candidate evaluation.
            
    return None
