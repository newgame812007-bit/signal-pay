//! SalesLog: public, tamper-proof proof of sales AND of signal accuracy for Signal Pay.
//!
//! 1. Sales: the merchant calls `record_sale` after each delivered order.
//! 2. Track record (commit-reveal): when a signal is first sold, the merchant
//!    commits `sha256(salt || direction || entry_price)` on-chain. Paying
//!    customers see the signal; the public only sees a hash, so the product is
//!    not given away. After the signal's horizon has passed, the merchant
//!    reveals it with the exit price; the contract checks the hash, that the
//!    horizon really elapsed, and scores the signal as a win or a loss.
//!    A seller can't hide losing calls (every commitment is counted as open
//!    until settled) and can't edit a call after the fact (the hash wouldn't match).
#![no_std]
use soroban_sdk::{
    contract, contractevent, contractimpl, contracttype, Address, Bytes, BytesN, Env, String, Symbol,
};

pub const UP: u32 = 1;
pub const DOWN: u32 = 2;

#[contracttype]
#[derive(Clone)]
enum DataKey {
    Admin,
    Total,
    Count(Symbol),
    Order(String),
    Stats,
    Signal(u32),
}

#[contracttype]
#[derive(Clone, Debug, PartialEq)]
pub struct Stats {
    pub signals: u32,
    pub settled: u32,
    pub wins: u32,
    pub losses: u32,
}

#[contracttype]
#[derive(Clone, Debug, PartialEq)]
pub struct Signal {
    pub asset: Symbol,
    pub commitment: BytesN<32>,
    pub committed_at: u64,
    pub horizon: u64,
    pub settled: bool,
    pub direction: u32,
    pub entry: i128,
    pub exit: i128,
    pub win: bool,
}

#[contractevent]
pub struct Sale {
    #[topic]
    pub asset_symbol: Symbol,
    pub order: String,
    pub payment_tx: String,
    pub total: u64,
}

#[contractevent]
pub struct Committed {
    #[topic]
    pub asset: Symbol,
    pub id: u32,
    pub commitment: BytesN<32>,
    pub horizon: u64,
}

#[contractevent]
pub struct Settled {
    #[topic]
    pub asset: Symbol,
    pub id: u32,
    pub direction: u32,
    pub entry: i128,
    pub exit: i128,
    pub win: bool,
}

const DAY_IN_LEDGERS: u32 = 17_280;
const BUMP: u32 = 30 * DAY_IN_LEDGERS;
const THRESHOLD: u32 = BUMP - DAY_IN_LEDGERS;

fn admin(env: &Env) -> Address {
    env.storage().instance().get(&DataKey::Admin).unwrap()
}

fn stats_of(env: &Env) -> Stats {
    env.storage().instance().get(&DataKey::Stats).unwrap_or(Stats { signals: 0, settled: 0, wins: 0, losses: 0 })
}

fn put_persistent<V: soroban_sdk::IntoVal<Env, soroban_sdk::Val>>(env: &Env, key: &DataKey, val: &V) {
    env.storage().persistent().set(key, val);
    env.storage().persistent().extend_ttl(key, THRESHOLD, BUMP);
}

/// sha256(salt(32) || direction(4, big-endian) || entry(16, big-endian two's complement))
pub fn commitment_of(env: &Env, direction: u32, entry: i128, salt: &BytesN<32>) -> BytesN<32> {
    let mut b = Bytes::from_array(env, &salt.to_array());
    b.extend_from_array(&direction.to_be_bytes());
    b.extend_from_array(&entry.to_be_bytes());
    env.crypto().sha256(&b).into()
}

#[contract]
pub struct SalesLog;

#[contractimpl]
impl SalesLog {
    pub fn __constructor(env: Env, admin: Address) {
        env.storage().instance().set(&DataKey::Admin, &admin);
        env.storage().instance().set(&DataKey::Total, &0u64);
    }

    // ---------- sales ----------

    /// Record one delivered order. Only the merchant can call it, and each
    /// order memo can be recorded once. Returns the new total.
    pub fn record_sale(env: Env, order: String, asset_symbol: Symbol, payment_tx: String) -> u64 {
        admin(&env).require_auth();
        let order_key = DataKey::Order(order.clone());
        if env.storage().persistent().has(&order_key) {
            panic!("order already recorded");
        }
        put_persistent(&env, &order_key, &payment_tx);

        let count_key = DataKey::Count(asset_symbol.clone());
        let count: u64 = env.storage().persistent().get(&count_key).unwrap_or(0) + 1;
        put_persistent(&env, &count_key, &count);

        let total: u64 = env.storage().instance().get(&DataKey::Total).unwrap_or(0) + 1;
        env.storage().instance().set(&DataKey::Total, &total);
        env.storage().instance().extend_ttl(THRESHOLD, BUMP);

        Sale { asset_symbol, order, payment_tx, total }.publish(&env);
        total
    }

    pub fn total(env: Env) -> u64 {
        env.storage().instance().get(&DataKey::Total).unwrap_or(0)
    }

    pub fn count(env: Env, asset_symbol: Symbol) -> u64 {
        env.storage().persistent().get(&DataKey::Count(asset_symbol)).unwrap_or(0)
    }

    pub fn payment_of(env: Env, order: String) -> Option<String> {
        env.storage().persistent().get(&DataKey::Order(order))
    }

    // ---------- signal track record ----------

    /// Commit a hidden signal. Returns its id (1, 2, 3...).
    pub fn commit_signal(env: Env, asset: Symbol, commitment: BytesN<32>, horizon: u64) -> u32 {
        admin(&env).require_auth();
        if horizon == 0 {
            panic!("horizon must be > 0");
        }
        let mut st = stats_of(&env);
        st.signals += 1;
        let id = st.signals;
        let sig = Signal {
            asset: asset.clone(),
            commitment: commitment.clone(),
            committed_at: env.ledger().timestamp(),
            horizon,
            settled: false,
            direction: 0,
            entry: 0,
            exit: 0,
            win: false,
        };
        put_persistent(&env, &DataKey::Signal(id), &sig);
        env.storage().instance().set(&DataKey::Stats, &st);
        env.storage().instance().extend_ttl(THRESHOLD, BUMP);
        Committed { asset, id, commitment, horizon }.publish(&env);
        id
    }

    /// Reveal and score a signal once its horizon has passed.
    pub fn settle(env: Env, id: u32, direction: u32, entry: i128, salt: BytesN<32>, exit: i128) -> bool {
        admin(&env).require_auth();
        let key = DataKey::Signal(id);
        let mut sig: Signal = env.storage().persistent().get(&key).expect("unknown signal");
        if sig.settled {
            panic!("already settled");
        }
        if env.ledger().timestamp() < sig.committed_at + sig.horizon {
            panic!("horizon not reached");
        }
        if direction != UP && direction != DOWN {
            panic!("bad direction");
        }
        if commitment_of(&env, direction, entry, &salt) != sig.commitment {
            panic!("reveal does not match commitment");
        }
        let win = if direction == UP { exit > entry } else { exit < entry };
        sig.settled = true;
        sig.direction = direction;
        sig.entry = entry;
        sig.exit = exit;
        sig.win = win;
        put_persistent(&env, &key, &sig);

        let mut st = stats_of(&env);
        st.settled += 1;
        if win {
            st.wins += 1;
        } else {
            st.losses += 1;
        }
        env.storage().instance().set(&DataKey::Stats, &st);
        env.storage().instance().extend_ttl(THRESHOLD, BUMP);
        Settled { asset: sig.asset, id, direction, entry, exit, win }.publish(&env);
        win
    }

    pub fn stats(env: Env) -> Stats {
        stats_of(&env)
    }

    pub fn signal(env: Env, id: u32) -> Option<Signal> {
        env.storage().persistent().get(&DataKey::Signal(id))
    }

    pub fn admin(env: Env) -> Address {
        admin(&env)
    }
}

#[cfg(test)]
mod test;
