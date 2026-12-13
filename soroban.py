"""Talk to the SalesLog Soroban contract (deploy + record_sale + read totals)."""
import hashlib
import os
from datetime import datetime

from stellar_sdk import Keypair, Network, Server, SorobanServer, TransactionBuilder, scval, xdr
from stellar_sdk.soroban_rpc import GetTransactionStatus, SendTransactionStatus

from config import HORIZON_URL, MERCHANT_SECRET

RPC_URL = os.getenv("SOROBAN_RPC_URL", "https://soroban-testnet.stellar.org")
CONTRACT_ID = os.getenv("SALES_CONTRACT_ID", "")
PASSPHRASE = (
    Network.TESTNET_NETWORK_PASSPHRASE if "testnet" in HORIZON_URL else Network.PUBLIC_NETWORK_PASSPHRASE
)


def enabled() -> bool:
    return bool(CONTRACT_ID and MERCHANT_SECRET)


def _network_now() -> int:
    """Latest ledger close time: never trust the local clock for time bounds."""
    latest = Server(HORIZON_URL).ledgers().order(desc=True).limit(1).call()["_embedded"]["records"][0]
    return int(datetime.fromisoformat(latest["closed_at"].replace("Z", "+00:00")).timestamp())


def _return_value(result_meta_xdr: str):
    meta = xdr.TransactionMeta.from_xdr(result_meta_xdr)
    body = meta.v4 or meta.v3
    return body.soroban_meta.return_value


def _submit(add_op, kp: Keypair):
    server = SorobanServer(RPC_URL)
    tb = TransactionBuilder(server.load_account(kp.public_key), PASSPHRASE, base_fee=100)
    add_op(tb)
    tx = tb.add_time_bounds(0, _network_now() + 300).build()
    tx = server.prepare_transaction(tx)  # simulate: adds footprint, resources and auth
    tx.sign(kp)
    sent = server.send_transaction(tx)
    if sent.status == SendTransactionStatus.ERROR:
        raise RuntimeError(f"send failed: {sent.error_result_xdr}")
    res = server.poll_transaction(sent.hash)
    if res.status != GetTransactionStatus.SUCCESS:
        raise RuntimeError(f"transaction {sent.hash} ended as {res.status}")
    return sent.hash, _return_value(res.result_meta_xdr)


def deploy(wasm: bytes, admin_secret: str) -> str:
    """Upload the wasm and create the contract with the merchant as admin. Returns contract ID."""
    kp = Keypair.from_secret(admin_secret)
    _submit(lambda tb: tb.append_upload_contract_wasm_op(wasm), kp)  # idempotent
    wasm_hash = hashlib.sha256(wasm).digest()
    _, ret = _submit(
        lambda tb: tb.append_create_contract_op(
            wasm_hash, kp.public_key, constructor_args=[scval.to_address(kp.public_key)]
        ),
        kp,
    )
    return scval.from_address(ret).address


def record_sale(order: str, symbol: str, payment_tx: str) -> tuple[str, int]:
    """Write one sale on-chain. Returns (soroban tx hash, new total)."""
    kp = Keypair.from_secret(MERCHANT_SECRET)
    tx_hash, ret = _submit(
        lambda tb: tb.append_invoke_contract_function_op(
            CONTRACT_ID,
            "record_sale",
            [scval.to_string(order), scval.to_symbol(symbol), scval.to_string(payment_tx)],
        ),
        kp,
    )
    return tx_hash, scval.from_uint64(ret)


def read_total() -> int:
    """Read-only call via simulation (no fee, no signature needed beyond a source account)."""
    kp = Keypair.from_secret(MERCHANT_SECRET)
    server = SorobanServer(RPC_URL)
    tx = (
        TransactionBuilder(server.load_account(kp.public_key), PASSPHRASE, base_fee=100)
        .append_invoke_contract_function_op(CONTRACT_ID, "total", [])
        .add_time_bounds(0, _network_now() + 300)
        .build()
    )
    sim = server.simulate_transaction(tx)
    if sim.error:
        raise RuntimeError(sim.error)
    return scval.from_uint64(xdr.SCVal.from_xdr(sim.results[0].xdr))


def contract_link() -> str:
    net = "testnet" if "testnet" in HORIZON_URL else "public"
    return f"https://stellar.expert/explorer/{net}/contract/{CONTRACT_ID}"
