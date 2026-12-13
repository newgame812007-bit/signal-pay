"""Switch the demo to testnet USDC (Circle).

Adds a USDC trustline to the merchant and the demo buyer, then tells you how to
get free testnet USDC from Circle's faucet. Afterwards set in .env:
    ASSET_CODE=USDC
    ASSET_ISSUER=GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5
    PRICE=0.1
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from stellar_sdk import Asset, Keypair, Server, TransactionBuilder  # noqa: E402

import soroban  # noqa: E402  (network time + passphrase helpers)
from config import HORIZON_URL  # noqa: E402

USDC = Asset("USDC", "GBBD47IF6LWK7P7MDEVSCWR7DPUWV3NY3DTQEVFL4NAT4AQH3ZLLFLA5")
server = Server(HORIZON_URL)


def has_trustline(pub: str) -> bool:
    for b in server.accounts().account_id(pub).call()["balances"]:
        if b.get("asset_code") == USDC.code and b.get("asset_issuer") == USDC.issuer:
            return True
    return False


def add_trustline(secret: str, label: str) -> None:
    kp = Keypair.from_secret(secret)
    if has_trustline(kp.public_key):
        print(f"{label}: USDC trustline already there ({kp.public_key})")
        return
    tx = (
        TransactionBuilder(server.load_account(kp.public_key), soroban.PASSPHRASE, base_fee=100)
        .append_change_trust_op(USDC)
        .add_time_bounds(0, soroban.network_now() + 300)
        .build()
    )
    tx.sign(kp)
    server.submit_transaction(tx)
    print(f"{label}: USDC trustline added ({kp.public_key})")


for name in ("MERCHANT_SECRET", "BUYER_SECRET"):
    secret = os.environ.get(name)
    if not secret:
        raise SystemExit(f"Set {name} in .env first.")
    add_trustline(secret, name.split("_")[0].title())

buyer = Keypair.from_secret(os.environ["BUYER_SECRET"]).public_key
print(
    "\nNext: open https://faucet.circle.com , choose Stellar Testnet + USDC, and paste the buyer address:\n"
    f"{buyer}\n\nThen in .env set ASSET_CODE=USDC, ASSET_ISSUER={USDC.issuer}, PRICE=0.1 and restart the bot."
)
