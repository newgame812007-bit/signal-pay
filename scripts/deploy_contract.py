"""Deploy the SalesLog contract to testnet, with the merchant account as admin.

Usage: python scripts/deploy_contract.py path/to/sales_log.wasm
Needs MERCHANT_SECRET in .env. Prints the contract ID to put in .env as SALES_CONTRACT_ID.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import soroban  # noqa: E402
from config import MERCHANT_SECRET  # noqa: E402

if not MERCHANT_SECRET:
    raise SystemExit("Set MERCHANT_SECRET in .env first.")
path = sys.argv[1] if len(sys.argv) > 1 else "sales_log.wasm"
with open(path, "rb") as f:
    wasm = f.read()
print(f"Deploying {path} ({len(wasm)} bytes) to {soroban.RPC_URL} ...")
contract_id = soroban.deploy(wasm, MERCHANT_SECRET)
print("\nDone. Add this line to .env:\n")
print(f"SALES_CONTRACT_ID={contract_id}")
