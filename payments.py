"""Watch the merchant account on Horizon and match incoming payments to orders."""
from decimal import Decimal

from datetime import datetime

from stellar_sdk import Asset, Keypair, Network, Server, TransactionBuilder

from config import ASSET_CODE, ASSET_ISSUER, HORIZON_URL, MERCHANT_PUBLIC, MERCHANT_SECRET


def asset_matches(rec: dict) -> bool:
    if ASSET_CODE.upper() == "XLM":
        return rec.get("asset_type") == "native"
    return rec.get("asset_code") == ASSET_CODE and rec.get("asset_issuer") == ASSET_ISSUER


def is_incoming(rec: dict) -> bool:
    """Successful payment of our asset to the merchant (any amount)."""
    return (
        rec.get("type") == "payment"
        and rec.get("to") == MERCHANT_PUBLIC
        and rec.get("from") != MERCHANT_PUBLIC
        and rec.get("transaction_successful", True)
        and asset_matches(rec)
    )


def is_valid_payment(rec: dict, order_price: str) -> bool:
    """A record pays an order if it is a successful payment to us, right asset, enough amount."""
    return (
        rec.get("type") == "payment"
        and rec.get("to") == MERCHANT_PUBLIC
        and rec.get("transaction_successful", True)
        and asset_matches(rec)
        and Decimal(rec["amount"]) >= Decimal(order_price)
    )


def memo_of(rec: dict) -> str:
    tx = rec.get("transaction") or {}
    return (tx.get("memo") or "").strip() if tx.get("memo_type") == "text" else ""


def fetch_new_payments(cursor: str, limit: int = 50):
    """Return (records, new_cursor). Records include the joined transaction (for the memo)."""
    server = Server(HORIZON_URL)
    resp = (
        server.payments()
        .for_account(MERCHANT_PUBLIC)
        .cursor(cursor)
        .order(desc=False)
        .limit(limit)
        .join("transactions")
        .call()
    )
    records = resp["_embedded"]["records"]
    new_cursor = records[-1]["paging_token"] if records else cursor
    return records, new_cursor


def initial_cursor() -> str:
    """Paging token of the newest existing payment, so we start right after it.

    (Horizon's "now" cursor is only meant for streaming; with polling it would
    keep skipping payments that land between two polls.)
    """
    server = Server(HORIZON_URL)
    resp = server.payments().for_account(MERCHANT_PUBLIC).order(desc=True).limit(1).call()
    records = resp["_embedded"]["records"]
    return records[0]["paging_token"] if records else "0"


def refunds_enabled() -> bool:
    return bool(MERCHANT_SECRET)


def _asset() -> Asset:
    return Asset.native() if ASSET_CODE.upper() == "XLM" else Asset(ASSET_CODE, ASSET_ISSUER)


def send_refund(to: str, amount: str, memo: str) -> str:
    """Send `amount` back to `to`. Returns the refund transaction hash."""
    server = Server(HORIZON_URL)
    kp = Keypair.from_secret(MERCHANT_SECRET)
    passphrase = (
        Network.TESTNET_NETWORK_PASSPHRASE if "testnet" in HORIZON_URL else Network.PUBLIC_NETWORK_PASSPHRASE
    )
    # Network clock, not the local one (avoids tx_too_late on machines with a wrong clock).
    latest = server.ledgers().order(desc=True).limit(1).call()["_embedded"]["records"][0]
    now = int(datetime.fromisoformat(latest["closed_at"].replace("Z", "+00:00")).timestamp())
    tx = (
        TransactionBuilder(server.load_account(kp.public_key), passphrase, base_fee=100)
        .append_payment_op(to, _asset(), amount)
        .add_text_memo(f"REFUND {memo}"[:28])
        .add_time_bounds(0, now + 300)
        .build()
    )
    tx.sign(kp)
    return server.submit_transaction(tx)["hash"]


def explorer_link(tx_hash: str) -> str:
    net = "testnet" if "testnet" in HORIZON_URL else "public"
    return f"https://stellar.expert/explorer/{net}/tx/{tx_hash}"
