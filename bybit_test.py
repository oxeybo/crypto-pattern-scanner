import urllib.request
import urllib.error

endpoints = [
    "https://api.bybit.com/v5/market/time",
    "https://api.bytick.com/v5/market/time",
]

for url in endpoints:
    print(f"\nTesting: {url}", flush=True)

    try:
        with urllib.request.urlopen(url, timeout=20) as response:
            print("HTTP status:", response.status, flush=True)
            print("Response:", response.read().decode()[:500], flush=True)

    except urllib.error.HTTPError as error:
        print("HTTP status:", error.code, flush=True)
        print("Response:", error.read().decode()[:500], flush=True)

    except Exception as error:
        print("Connection error:", repr(error), flush=True)
