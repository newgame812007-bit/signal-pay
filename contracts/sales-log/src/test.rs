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
