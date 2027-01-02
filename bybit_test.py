
import ccxt
import traceback

print("BYBIT MARKET DATA TEST", flush=True)

try:
    exchange = ccxt.bybit({
        "enableRateLimit": True,
        "options": {
            "defaultType": "swap",
        },
    })

    print("\nLoading Bybit markets...", flush=True)
    markets = exchange.load_markets()

    usdt_markets = [
        symbol for symbol, market in markets.items()
        if market.get("swap") and market.get("quote") == "USDT"
    ]

    print("Total markets:", len(markets), flush=True)
    print("USDT Futures markets:", len(usdt_markets), flush=True)
    print("Sample markets:", usdt_markets[:10], flush=True)

    print("\nFetching BTC/USDT Futures candles...", flush=True)
    candles = exchange.fetch_ohlcv(
        "BTC/USDT:USDT",
        timeframe="1h",
        limit=5
    )

    print("Candles received:", len(candles), flush=True)

    for candle in candles:
        print(candle, flush=True)

    print("\nBYBIT TEST SUCCESSFUL", flush=True)

except Exception as error:
    print("\nBYBIT TEST FAILED:", repr(error), flush=True)
    traceback.print_exc()

