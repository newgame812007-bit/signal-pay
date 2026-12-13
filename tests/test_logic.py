import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["MERCHANT_PUBLIC"] = "GMERCHANT"
os.environ["PRICE"] = "1"
import payments, store

def rec(**kw):
    base = {"type": "payment", "to": "GMERCHANT", "asset_type": "native", "amount": "1.0000000",
            "transaction_successful": True, "transaction_hash": "h1",
            "transaction": {"memo_type": "text", "memo": "SPABC"}}
    base.update(kw); return base

def test_valid():
    assert payments.is_valid_payment(rec(), "1")
def test_underpaid():
    assert not payments.is_valid_payment(rec(amount="0.5"), "1")
def test_wrong_dest():
    assert not payments.is_valid_payment(rec(to="GOTHER"), "1")
def test_wrong_asset():
    assert not payments.is_valid_payment(rec(asset_type="credit_alphanum4", asset_code="USDC"), "1")
def test_memo():
    assert payments.memo_of(rec()) == "SPABC"
    assert payments.memo_of(rec(transaction={"memo_type": "id", "memo": "5"})) == ""
def test_store_flow():
    con = store.connect(tempfile.mktemp())
    m = store.new_order(con, 42, "BTC", "1")
    assert store.get_pending(con, m)["chat_id"] == 42
    store.mark_paid(con, m, "h1")
    assert store.get_pending(con, m) is None
    assert store.tx_already_used(con, "h1")
    assert store.stats(con) == {"paid": 1}
