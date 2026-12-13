"""Signal track record: one signal per asset per horizon, committed on-chain
before any customer sees it, then revealed and scored when the horizon ends."""
import os
import threading
import time

import signals
import soroban
import store
from config import PRICE_SCALE, SIGNAL_HORIZON_SECONDS

# One signal per asset per window even if two customers pay at the same moment.
_lock = threading.Lock()

DIR_CODE = {"UP": soroban.UP, "DOWN": soroban.DOWN}


def _now() -> int:
    # Network time when the chain is in use (the contract checks ledger time);
    # local time otherwise.
    return soroban.network_now() if soroban.enabled() else int(time.time())


def get_or_create_signal(con, asset: str):
    """Every buyer within the same horizon gets the same, already-committed signal."""
    with _lock:
        return _get_or_create(con, asset)


def _get_or_create(con, asset: str):
    now = _now()
    row = store.open_signal(con, asset, now)
    if row:
        return row
    s = signals.get_signal(asset)
    entry = round(s["price"] * PRICE_SCALE)
    salt = os.urandom(32)
    chain_id, commit_tx = None, None
    if soroban.enabled():
        commit = soroban.commitment(DIR_CODE[s["direction"]], entry, salt)
        commit_tx, chain_id = soroban.commit_signal(asset, commit, SIGNAL_HORIZON_SECONDS)
    local_id = store.add_signal(
        con, chain_id=chain_id, asset=asset, direction=s["direction"], entry=entry, salt=salt.hex(),
        reason=s["reason"], created_at=now, horizon=SIGNAL_HORIZON_SECONDS, commit_tx=commit_tx,
    )
    return con.execute("SELECT * FROM signals WHERE local_id=?", (local_id,)).fetchone()


def settle_due(con) -> list:
    """Reveal and score every committed signal whose horizon has passed."""
    if not soroban.enabled():
        return []
    with _lock:
        return _settle_due(con)


def _settle_due(con) -> list:
    done = []
    for row in store.due_signals(con, _now()):
        exit_price = round(signals.get_price(row["asset"]) * PRICE_SCALE)
        tx, win = soroban.settle(
            row["chain_id"], DIR_CODE[row["direction"]], row["entry"], bytes.fromhex(row["salt"]), exit_price
        )
        store.mark_settled(con, row["local_id"], exit_price, win, tx)
        done.append((row, exit_price, win, tx))
    return done


def fmt_price(v: int) -> str:
    return f"{v / PRICE_SCALE:,.2f}"


def win_rate(stats: dict) -> str:
    settled = stats.get("settled", 0)
    return f"{100 * stats.get('wins', 0) / settled:.0f}%" if settled else "n/a"
