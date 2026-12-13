"""DEMO signal only.

A textbook rule (price vs 20-day simple moving average) so judges can run the
project end to end. It is NOT a trading strategy and not financial advice.
Swap `get_signal` for your own provider without touching payments or the
on-chain track record.
"""
import httpx

BINANCE = "https://data-api.binance.vision/api/v3"


def get_price(symbol: str) -> float:
    r = httpx.get(f"{BINANCE}/ticker/price", params={"symbol": f"{symbol}USDT"}, timeout=10)
    r.raise_for_status()
    return float(r.json()["price"])


def get_signal(symbol: str) -> dict:
    """Return {"direction": "UP"|"DOWN", "price": float, "reason": str}."""
    r = httpx.get(f"{BINANCE}/klines", params={"symbol": f"{symbol}USDT", "interval": "1d", "limit": 25}, timeout=10)
    r.raise_for_status()
    closes = [float(k[4]) for k in r.json()]
    last, ma20 = closes[-1], sum(closes[-20:]) / 20
    direction = "UP" if last > ma20 else "DOWN"
    reason = f"price {last:,.2f} is {'above' if direction == 'UP' else 'below'} its 20-day average {ma20:,.2f}"
    return {"direction": direction, "price": last, "reason": reason}
