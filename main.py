
import os
import time
import json
import requests
import pandas as pd
import mplfinance as mpf

from pathlib import Path
from datetime import datetime, timezone
from strategy import calculate_emas
from pattern_detector import detect_pattern


# SETTINGS
OKX_URL = "https://www.okx.com"
TELEGRAM_URL = "https://api.telegram.org"

TIMEFRAMES = ["15m", "30m", "1H", "2H"]
CANDLE_LIMIT = "300"

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

STATE_FILE = Path("alert_state.json")

session = requests.Session()


# LOAD AND SAVE ALERT HISTORY
def load_state():
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            print("Could not read alert history. Starting empty.")

    return {}


def save_state(state):
    STATE_FILE.write_text(
        json.dumps(state, indent=2)
    )


# GET ALL LIVE OKX USDT PERPETUAL CONTRACTS
def get_instruments():
    url = f"{OKX_URL}/api/v5/public/instruments"

    response = session.get(
        url,
        params={"instType": "SWAP"},
        timeout=30
    )

    response.raise_for_status()
    result = response.json()

    if result.get("code") != "0":
        raise RuntimeError(result.get("msg", "OKX API error"))

    instruments = [
        item["instId"]
        for item in result["data"]
        if item.get("settleCcy") == "USDT"
        and item.get("state") == "live"
    ]

    return instruments


# DOWNLOAD CONFIRMED CANDLES
def get_candles(symbol, timeframe):
    url = f"{OKX_URL}/api/v5/market/candles"

    response = session.get(
        url,
        params={
            "instId": symbol,
            "bar": timeframe,
            "limit": CANDLE_LIMIT
        },
        timeout=30
    )

    response.raise_for_status()
    result = response.json()

    if result.get("code") != "0":
        return None

    rows = result.get("data", [])

    if not rows:
        return None

    columns = [
        "timestamp",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "volume_currency",
        "volume_quote",
        "confirm"
    ]

    df = pd.DataFrame(rows, columns=columns)

    for column in ["open", "high", "low", "close"]:
        df[column] = pd.to_numeric(
            df[column],
            errors="coerce"
        )

    df["timestamp"] = pd.to_datetime(
        pd.to_numeric(df["timestamp"]),
        unit="ms",
        utc=True
    )

    # Only use completed candles.
    df = df[df["confirm"] == "1"]

    # Oldest candle first.
    df = df.sort_values("timestamp").reset_index(drop=True)

    df = df.dropna(
        subset=["open", "high", "low", "close"]
    )

    if len(df) < 230:
        return None

    df = calculate_emas(df)

    return df


# CHECK WHETHER PRICE TOUCHED FINAL SUPPORT
def check_support_touch(df, setup):
    support = float(setup["final_support"])
    death_index = int(setup["final_death_cross_index"])

    for i in range(death_index + 1, len(df)):
        candle = df.iloc[i]

        # Exact wick touch of the support level.
        if candle["low"] <= support <= candle["high"]:
            return True

        # Reject if either EMA is touched before support.
        touch_50 = (
            candle["low"] <= candle["ema50"]
            <= candle["high"]
        )

        touch_200 = (
            candle["low"] <= candle["ema200"]
            <= candle["high"]
        )

        if touch_50 or touch_200:
            return False

    return False


# CREATE TECHNICAL ANALYSIS CHART
def create_chart(df, symbol, timeframe, setup):
    chart = df.tail(100).copy()

    chart.index = pd.DatetimeIndex(
        chart["timestamp"]
    )

    filename = (
        f"chart_{symbol.replace('-', '_')}_{timeframe}.png"
    )

    levels = [
        float(setup["r1"]),
        float(setup["r2"]),
        float(setup["r3"]),
        float(setup["final_support"])
    ]

    mpf.plot(
        chart,
        type="candle",
        style="charles",
        mav=(50, 200),
        hlines=dict(
            hlines=levels,
            colors=["red", "orange", "purple", "green"],
            linestyle="dashed",
            linewidths=1
        ),
        title=f"{symbol} | {timeframe}",
        ylabel="Price",
        volume=False,
        figsize=(14, 8),
        savefig=filename
    )

    return filename


# SEND TELEGRAM ALERT
def send_telegram(message, image_path=None):

    if image_path and os.path.exists(image_path):

        url = (
            f"{TELEGRAM_URL}/bot{BOT_TOKEN}/sendPhoto"
        )

        with open(image_path, "rb") as photo:
            response = session.post(
                url,
                data={
                    "chat_id": CHAT_ID,
                    "caption": message
                },
                files={"photo": photo},
                timeout=40
            )

    else:

        url = (
            f"{TELEGRAM_URL}/bot{BOT_TOKEN}/sendMessage"
        )

        response = session.post(
            url,
            data={
                "chat_id": CHAT_ID,
                "text": message
            },
            timeout=30
        )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(
            "Telegram rejected the alert."
        )


# MAIN SCANNER
def scan():

    state = load_state()

    instruments = get_instruments()

    print(
        f"Found {len(instruments)} live "
        "USDT perpetual contracts."
    )

    for symbol in instruments:

        for timeframe in TIMEFRAMES:

            key = f"{symbol}_{timeframe}"

            try:
                print(f"Scanning {symbol} | {timeframe}")

                df = get_candles(symbol, timeframe)

                if df is None:
                    continue

                setup = detect_pattern(df)

                if setup is None:
                    continue

                # Wait for the exact final support touch.
                if not check_support_touch(df, setup):
                    continue

                # Use the actual final Death Cross timestamp.
                death_index = setup["final_death_cross_index"]

                death_time = str(
                    df.iloc[death_index]["timestamp"]
                )

                support = float(setup["final_support"])

                # Stable ID for this particular setup.
                alert_id = (
                    f"{death_time}_{support:.12g}"
                )

                # Do not send the same alert twice.
                if state.get(key) == alert_id:
                    continue

                # Generate chart.
                image_path = create_chart(
                    df,
                    symbol,
                    timeframe,
                    setup
                )

                message = (
                    "CRYPTO PATTERN ALERT\n\n"
                    f"Coin: {symbol}\n"
                    f"Timeframe: {timeframe}\n\n"
                    f"R1: {setup['r1']}\n"
                    f"R2: {setup['r2']}\n"
                    f"R3: {setup['r3']}\n\n"
                    f"Final Support: {support}\n\n"
                    "Signal: Final support touched\n"
                    "Confirmation: Candle wick\n"
                    "Time: "
                    f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"
                )

                # Send alert first.
                send_telegram(message, image_path)

                # Save alert history only after successful sending.
                state[key] = alert_id
                save_state(state)

                print(
                    f"TELEGRAM ALERT SENT: "
                    f"{symbol} {timeframe}"
                )

                if os.path.exists(image_path):
                    os.remove(image_path)

            except Exception as error:

                print(
                    f"ERROR: {symbol} {timeframe}: {error}"
                )

            time.sleep(0.12)

    save_state(state)

    print("SCAN COMPLETED.")


if __name__ == "__main__":
    scan()
