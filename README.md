# Signal Pay

**Pay-per-signal Telegram bot settled on Stellar.** Built for *Stellar Hacks: Full Orbit* (Dec 2026).

Most signal/alert services sell monthly subscriptions through card processors, which locks out
most of the world and forces buyers to commit before they trust the seller. Signal Pay sells
**one message for one on-chain payment**: no account, no card, no subscription. Each order gets a
unique memo, the bot watches the merchant account on Horizon, and the signal is delivered a few
seconds after the payment settles, with a Stellar Expert link as a receipt.

## How it works

```
User ──/buy BTC──▶ Bot ──▶ creates order (memo SPxxxxxxxx, price, 30-min expiry)
User ──payment + memo──▶ Stellar (testnet) 
Bot watcher ◀── Horizon /payments (join=transactions) every 5 s
   checks: to == merchant, asset, amount ≥ price, tx successful, memo matches, tx not reused
Bot ──signal + explorer link──▶ User
```

| File | Role |
| --- | --- |
| `bot.py` | Telegram commands `/start`, `/buy`, `/stats` and the payment watcher |
| `payments.py` | Horizon polling and payment validation |
| `store.py` | SQLite orders, expiry, replay protection, paging cursor |
| `signals.py` | **Demo** signal (price vs 20-day average). Pluggable: replace `get_signal()` |
| `scripts/setup_testnet.py` | Creates funded merchant + buyer testnet accounts via Friendbot |
| `scripts/pay.py` | Demo buyer: pays an order from the command line |
| `start_bot.bat`, `pay_test.bat` | Double-click launchers for Windows |

> The included signal is a textbook demo rule for judging purposes only. It is not a trading
> strategy and not financial advice.

## Run it (testnet, ~5 minutes)

Requires Python 3.10+.

```bash
git clone https://github.com/newgame812007-bit/signal-pay && cd signal-pay
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/setup_testnet.py                    # prints MERCHANT_* and BUYER_* keys
cp .env.example .env                               # Windows: copy .env.example .env
# edit .env: TELEGRAM_TOKEN (from @BotFather), MERCHANT_PUBLIC, BUYER_SECRET,
# and optionally MERCHANT_SECRET for automatic refunds
python bot.py
```

In Telegram: send `/buy BTC` to your bot, copy the memo, then pay from another terminal:

```bash
python scripts/pay.py SPXXXXXXXX
```

Any Stellar wallet on testnet works too (send `PRICE` XLM with the text memo).

## Tests

```bash
pip install pytest && python -m pytest -q tests
```

## Security notes

- Secrets live only in `.env` (git-ignored). The bot needs only the merchant **public** key.
- A transaction hash can pay only one order; orders expire after 30 minutes.
- Failed transactions, wrong assets and payments to other accounts are ignored.
- **Automatic refunds:** a payment with an order memo that is already paid, expired, unknown or
  too small is sent back to the payer (memo `REFUND SP...`) and the customer is notified.
  Enable by adding `MERCHANT_SECRET` to `.env` (testnet / dedicated hot wallet only).
  Transfers without an `SP...` memo are never touched.

## Roadmap

- USDC pricing (set `ASSET_CODE=USDC` and `ASSET_ISSUER`), already supported in config
- Soroban contract that records purchases on-chain as public proof of sales

## License

All rights reserved. Source is public for hackathon judging.
