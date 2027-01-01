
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


OKX_URL = "https://www.okx.com"
TELEGRAM_URL = "https://api.telegram.org"

TIMEFRAMES = ["15m", "30m", "1H", "2H"]
CANDLE_LIMIT = "300"

BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]

STATE_FILE = Path("alert_state.json")

session = requests.Session()


def load_state():
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except Exception:
            pass
    return {}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2))


def get_instruments():
    url = f"{OKX_URL}/api/v5/public/instruments"

    response = session.get(
        url,
        params={"instType": "SWAP"},
        timeout=20
    )
    response.raise_for_status()

    data = response.json()

    if data.get("code") != "0":
        raise RuntimeError(data.get("msg", "OKX instrument error"))

    return [
        item["instId"]
        for item in data["data"]
        if item.get("settleCcy") == "USDT"
        and item.get("state") == "live"
    ]


def get_candles(symbol, timeframe):
    url = f"{OKX_URL}/api/v5/market/candles"

    response = session.get(
        url,
        params={
            "instId": symbol,
            "bar": timeframe,
            "limit": CANDLE_LIMIT
        },
        timeout=20
    )
    response.raise_for_status()

    data = response.json()

    if data.get("code") != "0":
        return None

    rows = data.get("data", [])

    if not rows:
        return None

    columns = [
        "timestamp", "open", "high", "low", "close",
        "volume", "volume_currency", "volume_quote", "confirm"
    ]

    df = pd.DataFrame(rows, columns=columns)

    for col in ["open", "high", "low", "close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["timestamp"] = pd.to_datetime(
        pd.to_numeric(df["timestamp"]),
        unit="ms",
        utc=True
    )

    df = df[df["confirm"] == "1"]
    df = df.sort_values("timestamp").reset_index(drop=True)

    if len(df) < 220:
        return None

    df = calculate_emas(df)

    return df


def create_chart(df, symbol, timeframe, setup):
    chart = df.tail(100).copy()

    chart.index = pd.DatetimeIndex(chart["timestamp"])

    levels = [
        setup["r1"],
        setup["r2"],
        setup["r3"],
        setup["final_support"]
    ]

    labels = ["R1", "R2", "R3", "Final Support"]

    filename = (
        f"chart_{symbol.replace('-', '_')}_{timeframe}.png"
    )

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

    return filename, labels


def send_telegram(message, image_path=None):
    if image_path and os.path.exists(image_path):
        url = f"{TELEGRAM_URL}/bot{BOT_TOKEN}/sendPhoto"

        with open(image_path, "rb") as photo:
            response = session.post(
                url,
                data={
                    "chat_id": CHAT_ID,
                    "caption": message
                },
                files={"photo": photo},
                timeout=30
            )
    else:
        url = f"{TELEGRAM_URL}/bot{BOT_TOKEN}/sendMessage"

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
        raise RuntimeError("Telegram could not send the alert.")


def scan():
    state = load_state()

    instruments = get_instruments()

    print(f"Found {len(instruments)} live USDT perpetual contracts.")

    for symbol in instruments:

        for timeframe in TIMEFRAMES:

            key = f"{symbol}_{timeframe}"

            try:
                df = get_candles(symbol, timeframe)

                if df is None:
                    continue

                setup = detect_pattern(df)

                if setup is None:
                    continue

                # Find candles after the final Death Cross
                # that touched the exact final support.
                support = setup["final_support"]
                death_index = setup["final_death_cross_index"]

                touched = False

                for i in range(death_index + 1, len(df)):
                    candle = df.iloc[i]

                    if candle["low"] <= support <= candle["high"]:
                        touched = True
                        break

                    if (
                        candle["low"] <= candle["ema50"] <= candle["high"]
                        or candle["low"] <= candle["ema200"] <= candle["high"]
                    ):
                        break

                if not touched:
                    continue

                # Prevent duplicate alerts.
                candle_time = str(df.iloc[-1]["timestamp"])

                alert_id = (
                    f"{key}_{setup['final_death_cross_index']}_"
                    f"{support}_{candle_time}"
                )

                if state.get(key) == alert_id:
                    continue

                image_path, _ = create_chart(
                    df, symbol, timeframe, setup
                )

                message = (
                    f"CRYPTO PATTERN ALERT\n\n"
                    f"Coin: {symbol}\n"
                    f"Timeframe: {timeframe}\n\n"
                    f"R1: {setup['r1']}\n"
                    f"R2: {setup['r2']}\n"
                    f"R3: {setup['r3']}\n\n"
                    f"Final Support: {support}\n"
                    f"Alert: Price touched final support.\n"
                    f"Detection: Candle wick touch\n"
                    f"Time: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"
                )

                send_telegram(message, image_path)

                state[key] = alert_id
                save_state(state)

                if os.path.exists(image_path):
                    os.remove(image_path)

                print(f"ALERT SENT: {symbol} {timeframe}")

            except Exception as error:
                print(f"Error scanning {symbol} {timeframe}: {error}")

            time.sleep(0.12)

    save_state(state)
    print("Scan completed.")


if __name__ == "__main__":
    scan()
