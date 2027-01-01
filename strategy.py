
import pandas as pd


# =====================================
# EMA CALCULATIONS
# =====================================

def calculate_emas(df):

    df["EMA50"] = df["close"].ewm(
        span=50,
        adjust=False
    ).mean()

    df["EMA200"] = df["close"].ewm(
        span=200,
        adjust=False
    ).mean()

    return df


# =====================================
# SWING HIGH DETECTION
# Uses candle wicks
# =====================================

def find_swing_highs(df, candles=3):

    highs = []

    for i in range(candles, len(df) - candles):

        current_high = df.iloc[i]["high"]

        left = df.iloc[i-candles:i]["high"]
        right = df.iloc[i+1:i+1+candles]["high"]

        if (
            current_high > left.max()
            and current_high > right.max()
        ):
            highs.append({
                "index": i,
                "price": float(current_high),
                "type": "resistance"
            })

    return highs


# =====================================
# SWING LOW DETECTION
# Uses candle wicks
# =====================================

def find_swing_lows(df, candles=3):

    lows = []

    for i in range(candles, len(df) - candles):

        current_low = df.iloc[i]["low"]

        left = df.iloc[i-candles:i]["low"]
        right = df.iloc[i+1:i+1+candles]["low"]

        if (
            current_low < left.min()
            and current_low < right.min()
        ):
            lows.append({
                "index": i,
                "price": float(current_low),
                "type": "support"
            })

    return lows


# =====================================
# EMA CROSSOVER DETECTION
# =====================================

def detect_ema_crossovers(df):

    events = []

    for i in range(1, len(df)):

        previous_50 = df.iloc[i-1]["EMA50"]
        previous_200 = df.iloc[i-1]["EMA200"]

        current_50 = df.iloc[i]["EMA50"]
        current_200 = df.iloc[i]["EMA200"]

        if (
            previous_50 <= previous_200
            and current_50 > current_200
        ):
            events.append({
                "index": i,
                "type": "GOLDEN CROSS"
            })

        elif (
            previous_50 >= previous_200
            and current_50 < current_200
        ):
            events.append({
                "index": i,
                "type": "DEATH CROSS"
            })

    return events
