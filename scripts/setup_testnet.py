"""Create two funded TESTNET accounts (merchant + demo buyer) with Friendbot.

Prints the keys once. Put MERCHANT_PUBLIC in .env; keep secrets private.
Testnet only: these lumens have no value.
"""
import httpx
from stellar_sdk import Keypair

for name in ("MERCHANT", "BUYER"):
    kp = Keypair.random()
    httpx.get("https://friendbot.stellar.org", params={"addr": kp.public_key}, timeout=30).raise_for_status()
    print(f"{name}_PUBLIC={kp.public_key}")
    print(f"{name}_SECRET={kp.secret}")
