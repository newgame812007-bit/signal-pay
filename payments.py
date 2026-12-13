"""Watch the merchant account on Horizon and match incoming payments to orders."""
from decimal import Decimal

from stellar_sdk import Server

from config import ASSET_CODE, ASSET_ISSUER, HORIZON_URL, MERCHANT_PUBLIC


def asset_matches(rec: dict) -> bool:
    if ASSET_CODE.upper() == "XLM":
        return rec.get("asset_type") == "native"
    return rec.get("asset_code") == ASSET_CODE and rec.get("asset_issuer") == ASSET_ISSUER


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


def explorer_link(tx_hash: str) -> str:
    net = "testnet" if "testnet" in HORIZON_URL else "public"
    return f"https://stellar.expert/explorer/{net}/tx/{tx_hash}"
