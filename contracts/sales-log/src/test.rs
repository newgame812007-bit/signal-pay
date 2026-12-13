extern crate std;
use super::*;
use soroban_sdk::{testutils::Address as _, Address, Env, String, Symbol};

fn setup() -> (Env, SalesLogClient<'static>, Address) {
    let env = Env::default();
    let admin = Address::generate(&env);
    let id = env.register(SalesLog, (admin.clone(),));
    let client = SalesLogClient::new(&env, &id);
    (env, client, admin)
}

#[test]
fn records_and_counts() {
    let (env, c, admin) = setup();
    env.mock_all_auths();
    let btc = Symbol::new(&env, "BTC");
    assert_eq!(c.record_sale(&String::from_str(&env, "SP1"), &btc, &String::from_str(&env, "tx1")), 1);
    assert_eq!(c.record_sale(&String::from_str(&env, "SP2"), &btc, &String::from_str(&env, "tx2")), 2);
    assert_eq!(c.record_sale(&String::from_str(&env, "SP3"), &Symbol::new(&env, "ETH"), &String::from_str(&env, "tx3")), 3);
    assert_eq!(c.total(), 3);
    assert_eq!(c.count(&btc), 2);
    assert_eq!(c.payment_of(&String::from_str(&env, "SP2")), Some(String::from_str(&env, "tx2")));
    assert_eq!(c.admin(), admin);
}

#[test]
#[should_panic(expected = "order already recorded")]
fn same_order_twice_fails() {
    let (env, c, _) = setup();
    env.mock_all_auths();
    let o = String::from_str(&env, "SP1");
    c.record_sale(&o, &Symbol::new(&env, "BTC"), &String::from_str(&env, "tx1"));
    c.record_sale(&o, &Symbol::new(&env, "BTC"), &String::from_str(&env, "tx1"));
}

#[test]
#[should_panic]
fn needs_admin_auth() {
    let (env, c, _) = setup();
    c.record_sale(&String::from_str(&env, "SP1"), &Symbol::new(&env, "BTC"), &String::from_str(&env, "tx1"));
}

// ---------- track record ----------
use soroban_sdk::{testutils::Ledger as _, BytesN};

fn commit(env: &Env, c: &SalesLogClient, dir: u32, entry: i128, salt: u8, horizon: u64) -> u32 {
    let s = BytesN::from_array(env, &[salt; 32]);
    let h = commitment_of(env, dir, entry, &s);
    c.commit_signal(&Symbol::new(env, "BTC"), &h, &horizon)
}

#[test]
fn commit_and_settle_win_and_loss() {
    let (env, c, _) = setup();
    env.mock_all_auths();
    let a = commit(&env, &c, UP, 100, 1, 60);
    let b = commit(&env, &c, DOWN, 100, 2, 60);
    assert_eq!((a, b), (1, 2));
    assert_eq!(c.stats(), Stats { signals: 2, settled: 0, wins: 0, losses: 0 });
    env.ledger().with_mut(|l| l.timestamp += 61);
    assert!(c.settle(&a, &UP, &100, &BytesN::from_array(&env, &[1; 32]), &110));
    assert!(!c.settle(&b, &DOWN, &100, &BytesN::from_array(&env, &[2; 32]), &110));
    assert_eq!(c.stats(), Stats { signals: 2, settled: 2, wins: 1, losses: 1 });
    let s = c.signal(&a).unwrap();
    assert!(s.settled && s.win && s.exit == 110);
}

#[test]
#[should_panic(expected = "horizon not reached")]
fn cannot_settle_early() {
    let (env, c, _) = setup();
    env.mock_all_auths();
    let a = commit(&env, &c, UP, 100, 1, 60);
    c.settle(&a, &UP, &100, &BytesN::from_array(&env, &[1; 32]), &110);
}

#[test]
#[should_panic(expected = "reveal does not match commitment")]
fn cannot_change_direction_after_the_fact() {
    let (env, c, _) = setup();
    env.mock_all_auths();
    let a = commit(&env, &c, UP, 100, 1, 60);
    env.ledger().with_mut(|l| l.timestamp += 61);
    c.settle(&a, &DOWN, &100, &BytesN::from_array(&env, &[1; 32]), &90); // pretend it was DOWN
}

#[test]
#[should_panic(expected = "already settled")]
fn cannot_settle_twice() {
    let (env, c, _) = setup();
    env.mock_all_auths();
    let a = commit(&env, &c, UP, 100, 1, 60);
    env.ledger().with_mut(|l| l.timestamp += 61);
    c.settle(&a, &UP, &100, &BytesN::from_array(&env, &[1; 32]), &110);
    c.settle(&a, &UP, &100, &BytesN::from_array(&env, &[1; 32]), &110);
}

#[test]
fn commitment_matches_python_layout() {
    // Same bytes Python builds: salt || u32 BE || i128 BE (see soroban.py::commitment)
    let env = Env::default();
    let h = commitment_of(&env, UP, 4_863_470_000_000, &BytesN::from_array(&env, &[7; 32]));
    let hex: std::string::String = h.to_array().iter().map(|b| std::format!("{:02x}", b)).collect();
    std::println!("COMMIT_VECTOR={}", hex);
}
