"""Demo buyer: pay an order from the command line (testnet).

Usage: python scripts/pay.py <MEMO>
Needs BUYER_SECRET, MERCHANT_PUBLIC, PRICE in .env.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from stellar_sdk import Asset, Keypair, Network, Server, TransactionBuilder  # noqa: E402

from config import ASSET_CODE, ASSET_ISSUER, HORIZON_URL, MERCHANT_PUBLIC, PRICE  # noqa: E402

memo = sys.argv[1]
buyer = Keypair.from_secret(os.environ["BUYER_SECRET"])  # loaded from .env by config
server = Server(HORIZON_URL)
asset = Asset.native() if ASSET_CODE.upper() == "XLM" else Asset(ASSET_CODE, ASSET_ISSUER)
passphrase = Network.TESTNET_NETWORK_PASSPHRASE if "testnet" in HORIZON_URL else Network.PUBLIC_NETWORK_PASSPHRASE

# Use the network's clock, not this computer's: a wrong PC clock would cause tx_too_late.
from datetime import datetime  # noqa: E402

latest = server.ledgers().order(desc=True).limit(1).call()["_embedded"]["records"][0]
network_now = int(datetime.fromisoformat(latest["closed_at"].replace("Z", "+00:00")).timestamp())

tx = (
    TransactionBuilder(server.load_account(buyer.public_key), passphrase, base_fee=100)
    .append_payment_op(MERCHANT_PUBLIC, asset, PRICE)
    .add_text_memo(memo)
    .add_time_bounds(0, network_now + 300)
    .build()
)
tx.sign(buyer)
res = server.submit_transaction(tx)
print("sent:", res["hash"])
