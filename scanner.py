from __future__ import annotations

from dataclasses import dataclass, asdict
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


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["ema50"] = out["close"].ewm(span=50, adjust=False).mean()
    out["ema200"] = out["close"].ewm(span=200, adjust=False).mean()
    out["cross_up"] = (
        (out["ema50"].shift(1) <= out["ema200"].shift(1)) &
        (out["ema50"] > out["ema200"])
    )
    out["cross_down"] = (
        (out["ema50"].shift(1) >= out["ema200"].shift(1)) &
        (out["ema50"] < out["ema200"])
    )
    return out


def confirmed_swings(df: pd.DataFrame, left: int = 3, right: int = 3):
    """Return swing-high and swing-low indices, confirmed only after right candles."""
    highs, lows = [], []
    h = df["high"].to_numpy()
    l = df["low"].to_numpy()
    for i in range(left, len(df) - right):
        if h[i] >= np.max(h[i-left:i+right+1]) and np.count_nonzero(
            h[i] == h[i-left:i+right+1]
        ) == 1:
            highs.append(i)
        if l[i] <= np.min(l[i-left:i+right+1]) and np.count_nonzero(
            l[i] == l[i-left:i+right+1]
        ) == 1:
            lows.append(i)
    return highs, lows


def _first_index(values, start, end=None):
    stop = len(values) if end is None else min(end, len(values))
    for i in range(max(0, start), stop):
        if bool(values.iloc[i]):
            return i
    return None


def detect_completed_setup(df: pd.DataFrame, symbol: str, timeframe: str) -> Optional[Signal]:
    """
    Replays closed candles and returns a signal only when the full sequence is present.

    Operational interpretation:
    - Find an initial bearish EMA structure, then its first Golden Cross.
    - The saved alert support is the lowest confirmed swing-low wick after that
      Golden Cross and before the next Death Cross.
    - Identify R1 as the first confirmed swing high after the Golden Cross.
    - Require a later Death Cross, then a close above R1 with both EMAs above R1.
    - Require a wick retest of R1 closing at/above it while EMA50 > EMA200.
    - Require sequential R2 and R3 resistance closes.
    - Require EMA50 above R3 while EMA200 remains below R3, and EMA50 above R1.
    - Require the final Death Cross, then no candle wick to either EMA.
    - Alert when a later candle descends from above and its low touches support.
    """
    if len(df) < 260:
        return None
    d = add_indicators(df.reset_index(drop=True))
    swing_highs, swing_lows = confirmed_swings(d)
    sh_set, sl_set = set(swing_highs), set(swing_lows)

    # Stage A: initial bearish structure and first Golden Cross.
    bearish = (
        (d["close"] < d["ema50"]) &
        (d["close"] < d["ema200"]) &
        (d["ema50"] < d["ema200"])
    )
    initial_bear = _first_index(bearish, 200)
    if initial_bear is None:
        return None
    golden = _first_index(d["cross_up"], initial_bear + 1)
    if golden is None:
        return None

    # First subsequent Death Cross. The support is the lowest confirmed swing low
    # after the Golden Cross and before this Death Cross.
    first_death = _first_index(d["cross_down"], golden + 1)
    if first_death is None:
        return None
    support_swings = [i for i in swing_lows if golden < i < first_death]
    if not support_swings:
        return None
    support_idx = min(support_swings, key=lambda i: float(d.loc[i, "low"]))
    support = float(d.loc[support_idx, "low"])

    # R1: first confirmed swing high after Golden Cross and before first Death Cross.
    r1_candidates = [i for i in swing_highs if golden < i < first_death]
    if not r1_candidates:
        return None
    r1_idx = r1_candidates[0]
    r1 = float(d.loc[r1_idx, "high"])

    # Stage B: after first Death Cross, breakout of R1.
    breakout = None
    for i in range(first_death + 1, len(d)):
        row = d.loc[i]
        if (row["close"] > r1 and row["ema50"] > r1 and row["ema200"] > r1):
            breakout = i
            break
    if breakout is None:
        return None

    # Retest: wick reaches R1 and close holds above; bullish EMA order.
    retest = None
    for i in range(breakout + 1, len(d)):
        row = d.loc[i]
        if row["low"] <= r1 and row["close"] >= r1 and row["ema50"] > row["ema200"]:
            retest = i
            break
    if retest is None:
        return None

    # R2/R3 are the next two confirmed swing highs after the R1 retest.
    later_highs = [i for i in swing_highs if i > retest]
    if len(later_highs) < 2:
        return None
    r2_idx, r3_idx = later_highs[0], later_highs[1]
    r2, r3 = float(d.loc[r2_idx, "high"]), float(d.loc[r3_idx, "high"])
    if not (r2 > r1 and r3 > r2):
        return None

    # Price must close above R2, and EMA50 must cross above R3 while EMA200 stays below.
    r2_break = None
    for i in range(retest + 1, r3_idx + 1):
        if d.loc[i, "close"] > r2:
            r2_break = i
            break
    if r2_break is None:
        return None

    ema50_cross_r3 = None
    for i in range(max(r2_break + 1, r3_idx), len(d)):
        prev = d.loc[i - 1]
        row = d.loc[i]
        crossed = prev["ema50"] <= r3 and row["ema50"] > r3
        if crossed and row["ema200"] <= r3 and row["ema50"] > r1:
            ema50_cross_r3 = i
            break
    if ema50_cross_r3 is None:
        return None

    # Final Death Cross after R3 progression.
    final_death = _first_index(d["cross_down"], ema50_cross_r3 + 1)
    if final_death is None:
        return None

    # After final cross, no candle range may touch either EMA before support touch.
    # Only alert on a downward approach from above (previous close > support).
    for i in range(final_death + 1, len(d)):
        row = d.loc[i]
        ema50, ema200 = float(row["ema50"]), float(row["ema200"])
        touches_ema50 = float(row["low"]) <= ema50 <= float(row["high"])
        touches_ema200 = float(row["low"]) <= ema200 <= float(row["high"])
        if touches_ema50 or touches_ema200:
            return None
        if float(row["low"]) <= support and float(d.loc[i - 1, "close"]) > support:
            # Stable key identifies the setup using the symbol, timeframe and
            # timestamp of the saved support swing.
            support_time = str(d.loc[support_idx, "timestamp"])
            setup_key = f"{symbol}|{timeframe}|{support_time}|{support:.12g}"
            return Signal(
                symbol=symbol,
                timeframe=timeframe,
                support=support,
                touch_price=float(row["low"]),
                setup_key=setup_key,
                stage="FINAL_SUPPORT_TOUCHED",
                details={
                    "initial_bearish_index": initial_bear,
                    "golden_cross_index": golden,
                    "first_death_cross_index": first_death,
                    "support_swing_index": support_idx,
                    "r1": r1, "r2": r2, "r3": r3,
                    "r1_breakout_index": breakout,
                    "r1_retest_index": retest,
                    "r2_breakout_index": r2_break,
                    "ema50_above_r3_index": ema50_cross_r3,
                    "final_death_cross_index": final_death,
                    "touch_index": i,
                },
            )
    return None
