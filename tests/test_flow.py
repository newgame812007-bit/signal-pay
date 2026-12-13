"""End-to-end handle_record flow with Stellar and Telegram mocked out."""
import asyncio, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.update(MERCHANT_PUBLIC="GMERCHANT", PRICE="1", MERCHANT_SECRET="x", DB_PATH=tempfile.mktemp())
import bot, payments, store, track


class FakeBot:
    def __init__(self): self.sent = []
    async def send_message(self, chat_id, text): self.sent.append((chat_id, text))

class FakeApp:
    def __init__(self): self.bot = FakeBot()


def pay(memo, h, amount="1"):
    return {"type": "payment", "to": "GMERCHANT", "from": "GBUYER", "asset_type": "native",
            "amount": amount, "transaction_successful": True, "transaction_hash": h,
            "transaction": {"memo_type": "text", "memo": memo}}


def test_deliver_then_refund_duplicate(monkeypatch):
    refunds = []
    monkeypatch.setattr(track.signals, "get_signal",
                        lambda s: {"direction": "UP", "price": 100.0, "reason": f"demo {s}"})
    monkeypatch.setattr(payments, "send_refund", lambda to, amt, memo: refunds.append((to, amt, memo)) or "rh")
    app = FakeApp()
    memo = store.new_order(bot.con, 99, "BTC", "1")

    asyncio.run(bot.handle_record(app, pay(memo, "t1")))
    assert "BTC/USDT: UP at 100.00" in app.bot.sent[-1][1]

    asyncio.run(bot.handle_record(app, pay(memo, "t1")))       # same tx seen again: ignored
    assert len(app.bot.sent) == 1 and refunds == []

    asyncio.run(bot.handle_record(app, pay(memo, "t2")))       # second payment: refunded
    assert refunds == [("GBUYER", "1", memo)]
    assert "refunded" in app.bot.sent[-1][1]

    asyncio.run(bot.handle_record(app, pay("HELLO", "t3")))    # not our memo: untouched
    assert len(refunds) == 1
