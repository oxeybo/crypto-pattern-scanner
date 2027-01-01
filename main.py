
import json
import os
import time
from pathlib import Path

import ccxt
import pandas as pd
import requests

from scanner import detect_completed_setup

TIMEFRAME = os.getenv("TIMEFRAME", "1h")
OHLCV_LIMIT = int(os.getenv("OHLCV_LIMIT", "1000"))

STATE_FILE = Path("state.json")

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# Bybit is the priority. Binance runs independently.
EXCHANGE_IDS = ["bybit", "binanceusdm"]


def load_state():
    if not STATE_FILE.exists():
        return {"alerted": [], "last_run": None}

    try:
        state = json.loads(STATE_FILE.read_text())
        if not isinstance(state.get("alerted"), list):
            state["alerted"] = []
        return state

    except (json.JSONDecodeError, OSError):
        return {"alerted": [], "last_run": None}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2))


def send_telegram(message):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        raise RuntimeError("Missing Telegram secrets.")

    url = (
        f"https://api.telegram.org/"
        f"bot{TELEGRAM_TOKEN}/sendMessage"
    )

    response = requests.post(
        url,
        json={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": message,
            "disable_web_page_preview": True,
        },
        timeout=20,
    )

    response.raise_for_status()

    payload = response.json()

    if not payload.get("ok"):
        raise RuntimeError(f"Telegram error: {payload}")


def get_exchange(exchange_id):

    if exchange_id == "bybit":
        exchange = ccxt.bybit({
            "enableRateLimit": True,
            "timeout": 30000,
            "options": {
                "defaultType": "swap",
            },
        })

    elif exchange_id == "binanceusdm":
        exchange = ccxt.binanceusdm({
            "enableRateLimit": True,
            "timeout": 30000,
            "options": {
                "defaultType": "future",
            },
        })

    else:
        raise ValueError(f"Unsupported exchange: {exchange_id}")

    exchange.load_markets()

    return exchange


def eligible_symbols(exchange):

    symbols = []

    for symbol, market in exchange.markets.items():

        if (
            market.get("active")
            and market.get("swap")
            and market.get("linear")
            and market.get("quote") == "USDT"
            and market.get("settle") == "USDT"
        ):
            symbols.append(symbol)

    return sorted(set(symbols))


def fetch_frame(exchange, symbol):

    rows = exchange.fetch_ohlcv(
        symbol,
        timeframe=TIMEFRAME,
        limit=OHLCV_LIMIT,
    )

    if not rows or len(rows) < 260:
        return None

    frame = pd.DataFrame(
        rows,
        columns=[
            "timestamp",
            "open",
            "high",
            "low",
            "close",
            "volume",
        ],
    )

    # Ignore currently forming candle.
    frame = frame.iloc[:-1].reset_index(drop=True)

    return frame


def format_alert(signal, exchange_id):

    d = signal.details

    return (
        "🎯 FINAL SUPPORT ALERT\n\n"
        f"Exchange: {exchange_id.upper()}\n"
        f"Pair: {signal.symbol}\n"
        f"Timeframe: {signal.timeframe}\n"
        f"Saved support: {signal.support:.12g}\n"
        f"Touch candle low: {signal.touch_price:.12g}\n\n"

        "PATTERN CONFIRMATION\n"
        "✅ Initial bearish EMA structure\n"
        "✅ First Golden Cross\n"
        "✅ First subsequent Death Cross\n"
        "✅ R1 breakout and retest\n"
        "✅ R2 breakout and R3 progression\n"
        "✅ EMA50 crossed above R3 while EMA200 remained below\n"
        "✅ Final Death Cross\n"
        "✅ No EMA contact before support touch\n\n"

        f"R1: {d['r1']:.12g}\n"
        f"R2: {d['r2']:.12g}\n"
        f"R3: {d['r3']:.12g}\n\n"

        "Price has returned from above and touched the saved support."
    )


def scan_exchange(exchange_id, state):

    alerted = set(state.get("alerted", []))

    print(f"\nConnecting to {exchange_id.upper()}...")

    exchange = None

    try:

        exchange = get_exchange(exchange_id)

        symbols = eligible_symbols(exchange)

        print(
            f"{exchange_id.upper()} CONNECTION OK"
        )

        print(
            f"Eligible USDT perpetual pairs: {len(symbols)}"
        )

        if not symbols:
            raise RuntimeError("No eligible USDT perpetual markets found.")

        found = 0
        errors = 0
        processed = 0

        for number, symbol in enumerate(symbols, start=1):

            try:

                frame = fetch_frame(exchange, symbol)

                if frame is None:
                    continue

                processed += 1

                signal = detect_completed_setup(
                    frame,
                    symbol,
                    TIMEFRAME,
                )

                if signal:

                    # Exchange-specific duplicate protection.
                    alert_key = (
                        f"{exchange_id}:{signal.setup_key}"
                    )

                    # Also recognize keys saved by the old scanner.
                    if (
                        alert_key in alerted
                        or signal.setup_key in alerted
                    ):
                        print(
                            f"DUPLICATE SUPPRESSED: "
                            f"{exchange_id} {symbol}"
                        )

                    else:

                        send_telegram(
                            format_alert(signal, exchange_id)
                        )

                        alerted.add(alert_key)

                        state["alerted"] = sorted(alerted)

                        save_state(state)

                        found += 1

                        print(
                            f"ALERT SENT: {exchange_id} "
                            f"{symbol} support={signal.support}"
                        )

            except Exception as exc:

                errors += 1

                print(
                    f"ERROR {exchange_id} {symbol}: "
                    f"{type(exc).__name__}: {exc}"
                )

            time.sleep(0.15)

            if number % 50 == 0:

                print(
                    f"{exchange_id.upper()} Progress: "
                    f"{number}/{len(symbols)}"
                )

        state["alerted"] = sorted(alerted)

        save_state(state)

        print(f"\n{exchange_id.upper()} SCAN COMPLETE")
        print(f"Pairs with sufficient candles: {processed}")
        print(f"New alerts: {found}")
        print(f"Pair errors: {errors}")

        return True

    except Exception as exc:

        print(
            f"\n{exchange_id.upper()} CONNECTION/SCAN FAILED: "
            f"{type(exc).__name__}: {exc}"
        )

        return False

    finally:

        if exchange is not None:

            try:
                exchange.close()
            except Exception:
                pass


def main():

    print("=" * 55)
    print("AUTOMATIC CRYPTO PATTERN SCANNER")
    print("=" * 55)

    print(f"Timeframe: {TIMEFRAME}")
    print(f"OHLCV limit: {OHLCV_LIMIT}")

    state = load_state()

    results = {}

    # Each exchange runs independently.
    for exchange_id in EXCHANGE_IDS:

        results[exchange_id] = scan_exchange(
            exchange_id,
            state,
        )

    state["last_run"] = int(time.time())

    save_state(state)

    print("\n" + "=" * 55)
    print("FINAL EXCHANGE RESULTS")

    for exchange_id, success in results.items():

        print(
            f"{exchange_id.upper()}: "
            f"{'CONNECTED / SCANNED' if success else 'FAILED'}"
        )

    print("=" * 55)

    # Bybit is mandatory for this scanner run.
    if not results.get("bybit", False):

        raise RuntimeError(
            "Bybit did not complete successfully. "
            "Check the connection and logs."
        )

    print("BYBIT SCAN COMPLETED SUCCESSFULLY.")


if __name__ == "__main__":
    main()
