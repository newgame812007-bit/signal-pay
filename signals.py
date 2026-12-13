"""DEMO signal only.

This is a textbook rule (price vs 20-day simple moving average) so judges can
run the project end to end. It is NOT a trading strategy and not financial
advice. Swap `get_signal` for your own provider without touching payments.
"""
import httpx

BINANCE_KLINES = "https://data-api.binance.vision/api/v3/klines"


def sma(values, n):
    return sum(values[-n:]) / n


def get_signal(symbol: str) -> str:
    pair = f"{symbol}USDT"
    r = httpx.get(BINANCE_KLINES, params={"symbol": pair, "interval": "1d", "limit": 25}, timeout=10)
    r.raise_for_status()
    closes = [float(k[4]) for k in r.json()]
    last, ma20 = closes[-1], sma(closes, 20)
    side = "ABOVE" if last > ma20 else "BELOW"
    return (
        f"[DEMO] {symbol}/USDT daily close {last:,.2f} is {side} its 20-day average {ma20:,.2f}.\n"
        "Educational demo rule, not financial advice."
    )
