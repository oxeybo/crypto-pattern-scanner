import os
import json
import urllib.parse
import urllib.request
import urllib.error

token = os.getenv("TELEGRAM_BOT_TOKEN")
chat_id = os.getenv("TELEGRAM_CHAT_ID")

print("TELEGRAM DELIVERY TEST", flush=True)

if not token or not chat_id:
    print("ERROR: Telegram environment variables are missing.", flush=True)
else:
    url = f"https://api.telegram.org/bot{token}/sendMessage"

    data = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": "Crypto scanner Telegram test: delivery is working!"
    }).encode()

    request = urllib.request.Request(url, data=data, method="POST")

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            result = json.loads(response.read().decode())
            print("HTTP status:", response.status, flush=True)
            print("Telegram accepted:", result.get("ok"), flush=True)
            print("Description:", result.get("description", ""), flush=True)

    except urllib.error.HTTPError as error:
        body = error.read().decode()
        print("Telegram HTTP error:", error.code, flush=True)
        try:
            print("Description:", json.loads(body).get("description"), flush=True)
        except Exception:
            print("Response:", body[:300], flush=True)

    except Exception as error:
        print("Connection error:", repr(error), flush=True)
