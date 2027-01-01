
import os
import requests

# ==================================
# CONFIGURATION
# ==================================

OKX_BASE_URL = "https://www.okx.com"

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

TIMEFRAMES = ["15m", "30m", "1H", "2H"]


# ==================================
# TELEGRAM CONNECTION
# ==================================

def send_telegram(message):

    if not BOT_TOKEN or not CHAT_ID:
        print("Telegram credentials are missing.")
        return False

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    payload = {
        "chat_id": CHAT_ID,
        "text": message
    }

    try:
        response = requests.post(
            url,
            json=payload,
            timeout=20
        )

        response.raise_for_status()

        result = response.json()

        if result.get("ok"):
            print("Telegram message delivered.")
            return True

        print("Telegram rejected the message.")
        return False

    except requests.RequestException as error:
        print("Telegram connection failed:", error)
        return False


# ==================================
# OKX PUBLIC MARKET DATA
# ==================================

def get_okx_candles(symbol, timeframe, limit=300):

    url = f"{OKX_BASE_URL}/api/v5/market/candles"

    params = {
        "instId": symbol,
        "bar": timeframe,
        "limit": str(limit)
    }

    try:
        response = requests.get(
            url,
            params=params,
            timeout=20
        )

        response.raise_for_status()

        result = response.json()

        if result.get("code") != "0":
            print("OKX error:", result.get("msg"))
            return []

        return result.get("data", [])

    except requests.RequestException as error:
        print("OKX connection failed:", error)
        return []


# ==================================
# GET USDT PERPETUAL CONTRACTS
# ==================================

def get_usdt_perpetual_coins():

    url = f"{OKX_BASE_URL}/api/v5/public/instruments"

    params = {
        "instType": "SWAP"
    }

    try:
        response = requests.get(
            url,
            params=params,
            timeout=20
        )

        response.raise_for_status()

        result = response.json()

        if result.get("code") != "0":
            return []

        coins = [
            item["instId"]
            for item in result.get("data", [])
            if item.get("settleCcy") == "USDT"
            and item.get("state") == "live"
        ]

        return coins

    except requests.RequestException as error:
        print("Could not retrieve OKX instruments:", error)
        return []


# ==================================
# INITIAL CONNECTION TEST
# ==================================

def main():

    print("Starting Crypto Pattern Scanner...")

    coins = get_usdt_perpetual_coins()

    if not coins:
        print("No OKX USDT perpetual contracts retrieved.")
        return

    print(f"OKX connection successful.")
    print(f"Available USDT perpetual contracts: {len(coins)}")

    test_symbol = "BTC-USDT-SWAP"

    for timeframe in TIMEFRAMES:

        candles = get_okx_candles(
            test_symbol,
            timeframe
        )

        print(
            f"{test_symbol} | {timeframe} | "
            f"Candles retrieved: {len(candles)}"
        )

    send_telegram(
        "CRYPTO PATTERN SCANNER\n\n"
        "OKX connection: Successful\n"
        "Telegram connection: Successful\n"
        "Market: USDT Perpetual Futures\n"
        "Timeframes: 15M, 30M, 1H, 2H\n\n"
        "Connection test completed."
    )


if __name__ == "__main__":
    main()
