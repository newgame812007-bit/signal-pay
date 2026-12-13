"""Signal Pay: a Telegram bot that sells one signal per Stellar payment.

Flow: /buy BTC -> bot replies with address + amount + unique memo ->
user pays on Stellar -> watcher sees the payment on Horizon -> bot delivers.
"""
import asyncio
import logging

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

import payments
import soroban
import store
import track
from config import ASSET_CODE, MEMO_PREFIX, MERCHANT_PUBLIC, POLL_SECONDS, PRICE, SYMBOLS, TELEGRAM_TOKEN

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("signalpay")
# httpx logs full request URLs, which contain the bot token: keep them quiet.
logging.getLogger("httpx").setLevel(logging.WARNING)
con = store.connect()


async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Signal Pay - pay per signal on Stellar.\n"
        f"/buy <{'|'.join(SYMBOLS)}> - get a payment request ({PRICE} {ASSET_CODE})\n"
        "/stats - orders so far\n"
        "/proof - total sales verified on-chain (Soroban)\n"
        "/track - signal win rate, scored on-chain"
    )


async def buy(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    symbol = (ctx.args[0].upper() if ctx.args else "BTC")
    if symbol not in SYMBOLS:
        await update.message.reply_text(f"Choose one of: {', '.join(SYMBOLS)}")
        return
    memo = store.new_order(con, update.effective_chat.id, symbol, PRICE)
    await update.message.reply_text(
        f"Send exactly {PRICE} {ASSET_CODE} to:\n{MERCHANT_PUBLIC}\n\n"
        f"MEMO (text, required): {memo}\n\n"
        "Your signal arrives automatically after the payment confirms (~5 s)."
    )


async def stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    s = store.stats(con)
    await update.message.reply_text(f"Paid: {s.get('paid', 0)} | Pending: {s.get('pending', 0)}")


async def proof(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not soroban.enabled():
        await update.message.reply_text("On-chain sales log is not configured.")
        return
    total = await asyncio.to_thread(soroban.read_total)
    await update.message.reply_text(
        f"Verified sales recorded on Stellar: {total}\nContract: {soroban.contract_link()}"
    )


async def track_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not soroban.enabled():
        await update.message.reply_text("On-chain track record is not configured.")
        return
    st = await asyncio.to_thread(soroban.read_stats)
    open_ = st.get("signals", 0) - st.get("settled", 0)
    await update.message.reply_text(
        "Signal track record (scored by the contract, not by us):\n"
        f"Signals sealed: {st.get('signals', 0)} | Open: {open_}\n"
        f"Wins: {st.get('wins', 0)} | Losses: {st.get('losses', 0)} | Win rate: {track.win_rate(st)}\n"
        f"Contract: {soroban.contract_link()}"
    )


async def settle_loop(app: Application):
    while True:
        try:
            for row, exit_price, win, tx in await asyncio.to_thread(track.settle_due, con):
                result = "WIN" if win else "LOSS"
                log.info("signal #%s settled %s", row["chain_id"], result)
                msg = (
                    f"Signal #{row['chain_id']} ({row['asset']} {row['direction']} at {track.fmt_price(row['entry'])}) "
                    f"closed at {track.fmt_price(exit_price)}: {result}. Revealed and scored on-chain: "
                    f"{payments.explorer_link(tx)}"
                )
                for chat_id in store.buyers_of(con, row["local_id"]):
                    await app.bot.send_message(chat_id, msg)
        except Exception:
            log.exception("settle error")
        await asyncio.sleep(60)


async def watch_payments(app: Application):
    cursor = store.get_cursor(con)
    while True:
        try:
            if not cursor or cursor == "now":
                cursor = await asyncio.to_thread(payments.initial_cursor)
                store.set_cursor(con, cursor)
            records, cursor = await asyncio.to_thread(payments.fetch_new_payments, cursor)
            for rec in records:
                await handle_record(app, rec)
            store.set_cursor(con, cursor)
        except Exception:
            log.exception("watcher error")
        await asyncio.sleep(POLL_SECONDS)


async def handle_record(app: Application, rec: dict):
    memo = payments.memo_of(rec)
    tx_hash = rec.get("transaction_hash", "")
    # Only our own order memos; never touch unrelated transfers to the merchant.
    if not memo.startswith(MEMO_PREFIX) or not payments.is_incoming(rec):
        return
    if store.tx_already_used(con, tx_hash):
        return
    order = store.get_pending(con, memo)
    if order and payments.is_valid_payment(rec, order["price"]):
        await deliver(app, order, memo, tx_hash)
    else:
        await refund(app, rec, memo, tx_hash)


async def deliver(app: Application, order, memo: str, tx_hash: str):
    store.mark_paid(con, memo, tx_hash)
    log.info("paid %s by tx %s", memo, tx_hash)
    try:
        sig = await asyncio.to_thread(track.get_or_create_signal, con, order["symbol"])
    except Exception:
        log.exception("signal unavailable for %s", memo)
        await app.bot.send_message(
            order["chat_id"],
            f"Payment confirmed: {payments.explorer_link(tx_hash)}\n"
            "The signal source is unavailable right now; you will get a refund or the signal shortly.",
        )
        return
    store.add_delivery(con, memo, sig["local_id"], order["chat_id"])
    text = (
        f"[DEMO] {order['symbol']}/USDT: {sig['direction']} at {track.fmt_price(sig['entry'])}\n"
        f"Why: {sig['reason']}.\nEducational demo rule, not financial advice."
    )
    if sig["chain_id"]:
        hours = sig["horizon"] / 3600
        text += (
            f"\n\nSignal #{sig['chain_id']} was sealed on-chain before delivery "
            f"({payments.explorer_link(sig['commit_tx'])}). It is scored automatically "
            f"after {hours:g} h - see /track."
        )
    await app.bot.send_message(order["chat_id"], f"Payment confirmed: {payments.explorer_link(tx_hash)}\n\n{text}")
    if soroban.enabled():
        app.create_task(record_on_chain(app, order, memo, tx_hash))


async def record_on_chain(app: Application, order, memo: str, tx_hash: str):
    """Write the sale to the SalesLog contract: a public proof of sales anyone can audit."""
    try:
        sale_tx, total = await asyncio.to_thread(soroban.record_sale, memo, order["symbol"], tx_hash)
    except Exception:
        log.exception("on-chain record failed for %s", memo)
        return
    log.info("recorded %s on-chain as sale #%s", memo, total)
    await app.bot.send_message(
        order["chat_id"],
        f"Recorded on-chain as sale #{total}: {payments.explorer_link(sale_tx)}",
    )


async def refund(app: Application, rec: dict, memo: str, tx_hash: str):
    """Duplicate, late, unknown-memo or underpaid payment: send the money back."""
    if not payments.refunds_enabled():
        log.warning("payment %s (%s) needs a manual refund: MERCHANT_SECRET not set", tx_hash, memo)
        return
    try:
        refund_hash = await asyncio.to_thread(payments.send_refund, rec["from"], rec["amount"], memo)
    except Exception:
        log.exception("refund failed for %s", tx_hash)
        return
    store.record_refund(con, tx_hash, memo, refund_hash)
    log.info("refunded %s %s for %s", rec["amount"], ASSET_CODE, memo)
    order = store.get_order(con, memo)
    if order:
        await app.bot.send_message(
            order["chat_id"],
            f"This payment could not be matched to an open order (already paid, expired or too small), "
            f"so {rec['amount']} {ASSET_CODE} was refunded: {payments.explorer_link(refund_hash)}",
        )


_tasks = []


async def on_start(app: Application):
    _tasks.append(asyncio.create_task(watch_payments(app)))
    _tasks.append(asyncio.create_task(settle_loop(app)))


def main():
    if not TELEGRAM_TOKEN or not MERCHANT_PUBLIC:
        raise SystemExit("Set TELEGRAM_TOKEN and MERCHANT_PUBLIC in .env (see .env.example)")
    app = Application.builder().token(TELEGRAM_TOKEN).post_init(on_start).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("buy", buy))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("proof", proof))
    app.add_handler(CommandHandler("track", track_cmd))
    app.run_polling()


if __name__ == "__main__":
    main()
