//! SalesLog: a public, append-only proof of sales for Signal Pay.
//!
//! The merchant (admin, set once at deploy time) calls `record_sale` after each
//! delivered order. Anyone can read the totals, so buyers can verify the
//! seller's real sales volume on-chain instead of trusting screenshots.
#![no_std]
use soroban_sdk::{contract, contractevent, contractimpl, contracttype, Address, Env, String, Symbol};

#[contracttype]
#[derive(Clone)]
enum DataKey {
    Admin,
    Total,
    Count(Symbol),
    Order(String),
}

#[contractevent]
pub struct Sale {
    #[topic]
    pub asset_symbol: Symbol,
    pub order: String,
    pub payment_tx: String,
    pub total: u64,
}

const DAY_IN_LEDGERS: u32 = 17_280;
const BUMP: u32 = 30 * DAY_IN_LEDGERS;
const THRESHOLD: u32 = BUMP - DAY_IN_LEDGERS;

#[contract]
pub struct SalesLog;

#[contractimpl]
impl SalesLog {
    pub fn __constructor(env: Env, admin: Address) {
        env.storage().instance().set(&DataKey::Admin, &admin);
        env.storage().instance().set(&DataKey::Total, &0u64);
    }

    /// Record one delivered order. Only the merchant can call it, and each
    /// order memo can be recorded once. Returns the new total.
    pub fn record_sale(env: Env, order: String, asset_symbol: Symbol, payment_tx: String) -> u64 {
        let admin: Address = env.storage().instance().get(&DataKey::Admin).unwrap();
        admin.require_auth();

        let order_key = DataKey::Order(order.clone());
        if env.storage().persistent().has(&order_key) {
            panic!("order already recorded");
        }
        env.storage().persistent().set(&order_key, &payment_tx);
        env.storage().persistent().extend_ttl(&order_key, THRESHOLD, BUMP);

        let count_key = DataKey::Count(asset_symbol.clone());
        let count: u64 = env.storage().persistent().get(&count_key).unwrap_or(0) + 1;
        env.storage().persistent().set(&count_key, &count);
        env.storage().persistent().extend_ttl(&count_key, THRESHOLD, BUMP);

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

    /// Payment transaction recorded for an order memo, if any.
    pub fn payment_of(env: Env, order: String) -> Option<String> {
        env.storage().persistent().get(&DataKey::Order(order))
    }

    pub fn admin(env: Env) -> Address {
        env.storage().instance().get(&DataKey::Admin).unwrap()
    }
}

#[cfg(test)]
mod test;
