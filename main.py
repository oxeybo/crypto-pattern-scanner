
import json
import os
import time
from pathlib import Path

import ccxt
import pandas as pd
import requests

from scanner import detect_completed_setup


# =====================================================
# CONFIGURATION
# =====================================================

TIMEFRAME = os.getenv("TIMEFRAME", "1h")
OHLCV_LIMIT = int(os.getenv("OHLCV_LIMIT", "1000"))

STATE_FILE = Path("state.json")

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

EXCHANGE_NAME = "BYBIT"

# CCXT automatically adds "api." to this hostname.
BYBIT_HOSTNAME = "bytick.com"


# =====================================================
# DUPLICATE PROTECTION
# =====================================================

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

    STATE_FILE.write_text(
        json.dumps(state, indent=2)
    )


# =====================================================
# TELEGRAM
# =====================================================

def send_telegram(message):

    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        raise RuntimeError(
            "Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID."
        )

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
        raise RuntimeError(
            f"Telegram API error: {payload}"
        )


# =====================================================
# BYBIT CONNECTION
# =====================================================

def get_exchange():

    exchange = ccxt.bybit({
        "enableRateLimit": True,
        "timeout": 30000,
        "hostname": BYBIT_HOSTNAME,

        "options": {
            "defaultType": "swap",
            "defaultSubType": "linear",
            "defaultSettle": "USDT",

            # Load USDT linear perpetual markets only.
            "fetchMarkets": {
                "types": ["linear"]
            },
        },
    })

    print(
        f"Connecting to Bybit using api.{BYBIT_HOSTNAME}..."
    )

    print("Loading USDT linear perpetual markets...")

    exchange.load_markets()

    print("BYBIT CONNECTION SUCCESSFUL.")

    return exchange


# =====================================================
# USDT PERPETUAL MARKET SELECTION
# =====================================================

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


# =====================================================
# OHLCV DATA
# =====================================================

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

    # Ignore the currently forming candle.
    frame = frame.iloc[:-1].reset_index(drop=True)

    if len(frame) < 260:
        return None

    return frame


# =====================================================
# ALERT MESSAGE
# =====================================================

def format_alert(signal):

    d = signal.details

    return (
        "🎯 FINAL SUPPORT ALERT\n\n"

        "Exchange: BYBIT\n"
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


# =====================================================
# BYBIT SCANNER
# =====================================================

def scan_bybit():

    state = load_state()

    alerted = set(state.get("alerted", []))

    exchange = None

    found = 0
    errors = 0
    processed = 0

    try:

        exchange = get_exchange()

        symbols = eligible_symbols(exchange)

        print("\n" + "=" * 50)
        print("BYBIT USDT PERPETUAL SCANNER")
        print("=" * 50)

        print(
            f"Eligible USDT perpetual pairs: {len(symbols)}"
        )

        if not symbols:
            raise RuntimeError(
                "No eligible Bybit USDT perpetual markets found."
            )

        # Test actual candle access.
        test_symbol = symbols[0]

        print(f"\nTesting candle access: {test_symbol}")

        test_rows = exchange.fetch_ohlcv(
            test_symbol,
            timeframe=TIMEFRAME,
            limit=300,
        )

        if not test_rows or len(test_rows) < 260:
            raise RuntimeError(
                "Bybit candle data test failed."
            )

        print("BYBIT CANDLE DATA TEST PASSED.")

        # Full market scan.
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

                    alert_key = (
                        f"bybit:{signal.setup_key}"
                    )

                    if (
                        alert_key in alerted
                        or signal.setup_key in alerted
                    ):

                        print(
                            f"DUPLICATE SUPPRESSED: {symbol}"
                        )

                    else:

                        send_telegram(
                            format_alert(signal)
                        )

                        alerted.add(alert_key)

                        state["alerted"] = sorted(alerted)

                        save_state(state)

                        found += 1

                        print(
                            f"ALERT SENT: {symbol} "
                            f"support={signal.support}"
                        )

            except Exception as exc:

                errors += 1

                print(
                    f"ERROR {symbol}: "
                    f"{type(exc).__name__}: {exc}"
                )

            time.sleep(0.15)

            if number % 50 == 0:

                print(
                    f"Progress: {number}/{len(symbols)}"
                )

        state["alerted"] = sorted(alerted)

        state["last_run"] = int(time.time())

        save_state(state)

        print("\n" + "=" * 50)
        print("BYBIT SCAN COMPLETE")
        print("=" * 50)

        print(f"Pairs with sufficient candles: {processed}")
        print(f"New alerts: {found}")
        print(f"Pair errors: {errors}")

        print("\nBYBIT SCAN COMPLETED SUCCESSFULLY.")

    finally:

        if exchange is not None:

            try:
                exchange.close()
            except Exception:
                pass


# =====================================================
# MAIN
# =====================================================

def main():

    print("=" * 50)
    print("AUTOMATIC BYBIT PATTERN SCANNER")
    print("=" * 50)

    print(f"Exchange: {EXCHANGE_NAME}")
    print(f"API domain: api.{BYBIT_HOSTNAME}")
    print(f"Timeframe: {TIMEFRAME}")
    print(f"OHLCV limit: {OHLCV_LIMIT}")

    scan_bybit()


if __name__ == "__main__":
    main()
