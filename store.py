"""Tiny SQLite store for orders and the Horizon paging cursor."""
import secrets
import sqlite3
import time

from config import DB_PATH, ORDER_TTL_MINUTES

SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    memo        TEXT PRIMARY KEY,
    chat_id     INTEGER NOT NULL,
    symbol      TEXT NOT NULL,
    price       TEXT NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',  -- pending | paid | expired
    created_at  INTEGER NOT NULL,
    tx_hash     TEXT
);
CREATE TABLE IF NOT EXISTS kv (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS signals (
    local_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    chain_id     INTEGER,             -- id returned by commit_signal (NULL if on-chain log is off)
    asset        TEXT NOT NULL,
    direction    TEXT NOT NULL,       -- UP | DOWN
    entry        INTEGER NOT NULL,    -- price * 1e8
    salt         TEXT NOT NULL,       -- hex, secret until settlement
    reason       TEXT NOT NULL,
    created_at   INTEGER NOT NULL,    -- network time
    horizon      INTEGER NOT NULL,
    commit_tx    TEXT,
    settled      INTEGER NOT NULL DEFAULT 0,
    exit_price   INTEGER,
    win          INTEGER,
    settle_tx    TEXT
);
CREATE TABLE IF NOT EXISTS deliveries (memo TEXT PRIMARY KEY, signal_local_id INTEGER, chat_id INTEGER);
CREATE TABLE IF NOT EXISTS refunds (
    tx_hash     TEXT PRIMARY KEY,   -- incoming payment that was refunded
    memo        TEXT,
    refund_hash TEXT,
    created_at  INTEGER NOT NULL
);
"""


def connect(path: str = DB_PATH) -> sqlite3.Connection:
    # Used from the event loop and from worker threads (asyncio.to_thread).
    con = sqlite3.connect(path, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def new_order(con, chat_id: int, symbol: str, price: str) -> str:
    # Stellar text memos are max 28 bytes; 10 hex chars is plenty and easy to type.
    memo = "SP" + secrets.token_hex(4).upper()
    con.execute(
        "INSERT INTO orders (memo, chat_id, symbol, price, created_at) VALUES (?,?,?,?,?)",
        (memo, chat_id, symbol, price, int(time.time())),
    )
    con.commit()
    return memo


def get_pending(con, memo: str):
    row = con.execute(
        "SELECT * FROM orders WHERE memo=? AND status='pending'", (memo,)
    ).fetchone()
    if row and time.time() - row["created_at"] > ORDER_TTL_MINUTES * 60:
        con.execute("UPDATE orders SET status='expired' WHERE memo=?", (memo,))
        con.commit()
        return None
    return row


def mark_paid(con, memo: str, tx_hash: str) -> None:
    con.execute(
        "UPDATE orders SET status='paid', tx_hash=? WHERE memo=?", (tx_hash, memo)
    )
    con.commit()


def tx_already_used(con, tx_hash: str) -> bool:
    return (
        con.execute("SELECT 1 FROM orders WHERE tx_hash=?", (tx_hash,)).fetchone() is not None
        or con.execute("SELECT 1 FROM refunds WHERE tx_hash=?", (tx_hash,)).fetchone() is not None
    )


def get_order(con, memo: str):
    """Order in any status (used to tell a customer about a refund)."""
    return con.execute("SELECT * FROM orders WHERE memo=?", (memo,)).fetchone()


def record_refund(con, tx_hash: str, memo: str, refund_hash: str) -> None:
    con.execute(
        "INSERT INTO refunds (tx_hash, memo, refund_hash, created_at) VALUES (?,?,?,?)",
        (tx_hash, memo, refund_hash, int(time.time())),
    )
    con.commit()


def get_cursor(con) -> str:
    row = con.execute("SELECT v FROM kv WHERE k='cursor'").fetchone()
    return row["v"] if row else ""


def set_cursor(con, cursor: str) -> None:
    con.execute("INSERT OR REPLACE INTO kv (k, v) VALUES ('cursor', ?)", (cursor,))
    con.commit()


def stats(con) -> dict:
    rows = con.execute("SELECT status, COUNT(*) n FROM orders GROUP BY status").fetchall()
    return {r["status"]: r["n"] for r in rows}


# ---------- signals ----------

def open_signal(con, asset: str, now: int):
    """Latest signal for this asset whose horizon has not passed yet (reused for every buyer)."""
    return con.execute(
        "SELECT * FROM signals WHERE asset=? AND created_at + horizon > ? ORDER BY local_id DESC LIMIT 1",
        (asset, now),
    ).fetchone()


def add_signal(con, **f) -> int:
    cur = con.execute(
        "INSERT INTO signals (chain_id, asset, direction, entry, salt, reason, created_at, horizon, commit_tx)"
        " VALUES (:chain_id, :asset, :direction, :entry, :salt, :reason, :created_at, :horizon, :commit_tx)",
        f,
    )
    con.commit()
    return cur.lastrowid


def due_signals(con, now: int):
    return con.execute(
        "SELECT * FROM signals WHERE settled=0 AND chain_id IS NOT NULL AND created_at + horizon <= ?", (now,)
    ).fetchall()


def mark_settled(con, local_id: int, exit_price: int, win: bool, tx: str) -> None:
    con.execute(
        "UPDATE signals SET settled=1, exit_price=?, win=?, settle_tx=? WHERE local_id=?",
        (exit_price, int(win), tx, local_id),
    )
    con.commit()


def add_delivery(con, memo: str, signal_local_id: int, chat_id: int) -> None:
    con.execute("INSERT OR REPLACE INTO deliveries VALUES (?,?,?)", (memo, signal_local_id, chat_id))
    con.commit()


def buyers_of(con, signal_local_id: int):
    return [r["chat_id"] for r in con.execute(
        "SELECT DISTINCT chat_id FROM deliveries WHERE signal_local_id=?", (signal_local_id,))]
