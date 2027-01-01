# Crypto Pattern Scanner

Automated Binance USDT-margined perpetual-futures pattern scanner.

## Secrets
Add these under Settings -> Secrets and variables -> Actions:
- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

## Run locally
```bash
pip install -r requirements.txt
python -m unittest -v test_strategy.py
python main.py
```

## GitHub Actions
The workflow runs every five minutes and can also be started manually from Actions.

## Important strategy interpretation
The saved final alert support is the lowest confirmed 3-left/3-right swing-low wick
between the first Golden Cross and the first subsequent Death Cross. The scanner
replays available candle history and alerts when a later closed candle's low reaches
that level from above, after the final Death Cross and only if neither EMA has been
touched in the intervening candles.

The scanner only sends alerts; it does not place trades.
