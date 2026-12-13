# Signal Pay

**Pay-per-signal Telegram bot settled on Stellar, with a track record nobody can fake.**
Built for *Stellar Hacks: Full Orbit* (Dec 2026).

> **The problem.** Paid trading-signal groups are everywhere, and most "track records" are
> screenshots: losing calls quietly disappear, winners get edited in afterwards.
> **Signal Pay** sells each signal for a small on-chain payment and **seals every signal on
> Soroban before any customer sees it**, then lets the contract reveal and score it. The win rate
> is computed by the contract, not by the seller.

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
| `soroban.py` | Calls the Soroban contract: deploy, `record_sale`, `commit_signal`, `settle`, reads |
| `track.py` | One sealed signal per asset per window; settles due signals |
| `docs/index.html` | Public dashboard reading the contract from the browser |
| `contracts/sales-log` | Rust Soroban contract: sales log + commit-reveal signal track record |
| `signals.py` | **Demo** signal (price vs 20-day average). Pluggable: replace `get_signal()` |
| `scripts/setup_testnet.py` | Creates funded merchant + buyer testnet accounts via Friendbot |
| `scripts/pay.py` | Demo buyer: pays an order from the command line |
| `start_bot.bat`, `pay_test.bat`, `deploy_contract.bat` | Double-click launchers for Windows |

> The included signal is a textbook demo rule for judging purposes only. It is not a trading
> strategy and not financial advice.

## Track record nobody can fake (commit-reveal on Soroban)

1. **Seal.** The first time a signal is sold in a window, the bot commits
   `sha256(salt ‖ direction ‖ entry_price)` with `commit_signal`. The public only sees a hash, so
   paying customers still get something exclusive. The customer's message links to the sealing tx.
2. **Reuse.** Every buyer in the same window (default 24 h) gets the same sealed signal, so the
   seller can't send "UP" to some customers and "DOWN" to others.
3. **Score.** When the window ends, `settle` reveals direction, entry, salt and the exit price.
   The contract checks the hash, checks that the window really elapsed, and counts a win or a loss.
   Buyers of that signal get the result automatically.
4. **Audit.** `stats()` returns sealed / settled / wins / losses. A seller can't hide a losing
   call: every sealed signal is counted as *open* until it is settled. Telegram `/track` and the
   public dashboard show it.

Known limit (stated honestly): the exit price is supplied by the merchant at settlement and can be
checked against public market data; plugging in an on-chain price oracle (e.g. Reflector) is the
next step.

**Public dashboard:** [`docs/index.html`](docs/index.html), a static page that reads the contract
straight from Soroban RPC (no backend). Served with GitHub Pages; pass `?contract=C...` to point
it at any deployment.

## On-chain proof of sales (Soroban)

Signal sellers usually "prove" their track record with screenshots. Signal Pay writes every
delivered order to a **SalesLog** Soroban contract: order memo, asset, and the payment
transaction hash. Only the merchant can write (`require_auth`), each order can be recorded only
once, and anyone can read `total()`, `count(asset)` and `payment_of(order)` or watch the `sale`
events. The bot's `/proof` command shows the live total and a link to the contract.

```
payment (Horizon) ──▶ bot delivers signal ──▶ record_sale(memo, BTC, payment_tx) on Soroban
                                                    └─▶ event "sale" + totals anyone can audit
```

Build and deploy (no local Rust needed: GitHub Actions builds the wasm):

1. Actions tab → **Build contract** → download the `sales_log-wasm` artifact → put
   `sales_log.wasm` in the project folder. (Or build locally:
   `stellar contract build --manifest-path contracts/sales-log/Cargo.toml` with stellar-cli v30+.)
2. `python scripts/deploy_contract.py sales_log.wasm` (needs `MERCHANT_SECRET`).
3. Put the printed `SALES_CONTRACT_ID` in `.env` and restart the bot.

Contract tests (8): `cargo test --manifest-path contracts/sales-log/Cargo.toml`, covering win/loss
scoring, no early settlement, no changing a call after the fact, no double settlement, auth,
duplicate sales, and a hash test vector shared with the Python side.

## Live on testnet

| What | Link |
| --- | --- |
| SalesLog contract | [CB4YSQ6E…XYLHP](https://stellar.expert/explorer/testnet/contract/CB4YSQ6EBDFFXMSTPJVJ5E3UMZST4JWOWX3VOU6Z4WQXLV2MNFTXYLHP) |
| Merchant account | [GBZKNDZI…4MXFO](https://stellar.expert/explorer/testnet/account/GBZKNDZIIKKNIUX4UVRBOP7KE7UFZYAYKI2JDDCQXTFXT4YWLIR4MXFO) |
| Customer payment (BTC signal) | [d902cfe4…](https://stellar.expert/explorer/testnet/tx/d902cfe4dcb3f28c6ab341e9bc2ef2e3bc49a8f8177b2526a48cd29d498e7c4f) |
| Sale #1 recorded on Soroban | [416b537c…](https://stellar.expert/explorer/testnet/tx/416b537c892cc006bdf42bf7aa29ae4986452752bbd906be81827f4af0128bc3) |
| Automatic refund of a duplicate payment | [6d694744…](https://stellar.expert/explorer/testnet/tx/6d6947448101ef1d8bceaef66fc2047c0941ca196492defd57f1dc76aaac3bc4) |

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

## Stablecoin pricing (USDC)

XLM is the default so the demo works with Friendbot alone. To charge in Circle's testnet USDC:
run `python scripts/setup_usdc.py` (adds trustlines), get test USDC for the buyer at
faucet.circle.com, then set `ASSET_CODE=USDC`, `ASSET_ISSUER=GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5`,
`PRICE=0.1`. Payments, validation and refunds all follow the configured asset.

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

## License

All rights reserved. Source is public for hackathon judging.
