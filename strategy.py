
import pandas as pd


def calculate_emas(df):
    """
    Calculate EMA50 and EMA200.
    Returns the updated DataFrame.
    """

    df = df.copy()

    df["close"] = pd.to_numeric(
        df["close"], errors="coerce"
    )

    df["ema50"] = df["close"].ewm(
        span=50,
        adjust=False
    ).mean()

    df["ema200"] = df["close"].ewm(
        span=200,
        adjust=False
    ).mean()

    return df
