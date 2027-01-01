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


def load_state():
    if not STATE_FILE.exists():
        return {"alerted": [], "last_run": None}
    try:
        return json.loads(STATE_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return {"alerted": [], "last_run": None}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, indent=2))


def send_telegram(text):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        raise RuntimeError("Missing TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID secret.")
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    response = requests.post(
        url,
        json={"chat_id": TELEGRAM_CHAT_ID, "text": text, "disable_web_page_preview": True},
        timeout=20,
    )
    response.raise_for_status()
    payload = response.json()
    if not payload.get("ok"):
        raise RuntimeError(f"Telegram API error: {payload}")


def get_exchange():
    exchange = ccxt.binanceusdm({
        "enableRateLimit": True,
        "timeout": 30000,
        "options": {"defaultType": "future"},
    })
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
    rows = exchange.fetch_ohlcv(symbol, timeframe=TIMEFRAME, limit=OHLCV_LIMIT)
    if not rows or len(rows) < 260:
        return None
    frame = pd.DataFrame(
        rows, columns=["timestamp", "open", "high", "low", "close", "volume"]
    )
    # Exclude the currently forming candle; all strategy decisions use closed candles.
    if len(frame) > 1:
        frame = frame.iloc[:-1].reset_index(drop=True)
    return frame


def format_alert(signal):
    d = signal.details
    return (
        "🎯 FINAL SUPPORT ALERT\n\n"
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
        f"R1: {d['r1']:.12g}\nR2: {d['r2']:.12g}\nR3: {d['r3']:.12g}\n\n"
        "Price has returned from above and touched the saved support."
    )


def main():
    state = load_state()
    alerted = set(state.get("alerted", []))
    exchange = get_exchange()
    symbols = eligible_symbols(exchange)
    print(f"Binance connection OK. Eligible USDT perpetual pairs: {len(symbols)}")

    found = 0
    errors = 0
    for number, symbol in enumerate(symbols, start=1):
        try:
            frame = fetch_frame(exchange, symbol)
            if frame is None:
                continue
            signal = detect_completed_setup(frame, symbol, TIMEFRAME)
            if signal and signal.setup_key not in alerted:
                send_telegram(format_alert(signal))
                alerted.add(signal.setup_key)
                state["alerted"] = sorted(alerted)
                save_state(state)
                found += 1
                print(f"ALERT SENT: {symbol} support={signal.support}")
            elif signal:
                print(f"DUPLICATE SUPPRESSED: {symbol}")
        except Exception as exc:
            errors += 1
            print(f"ERROR {symbol}: {type(exc).__name__}: {exc}")
        # CCXT rate limiter is enabled; a small pause reduces API pressure.
        time.sleep(0.15)
        if number % 50 == 0:
            print(f"Progress: {number}/{len(symbols)}")

    state["alerted"] = sorted(alerted)
    state["last_run"] = int(time.time())
    save_state(state)
    print(f"Scan complete. New alerts: {found}. Pair errors: {errors}.")


if __name__ == "__main__":
    main()
