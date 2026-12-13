"""Settings loaded from .env (never commit .env)."""
import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
MERCHANT_PUBLIC = os.getenv("MERCHANT_PUBLIC", "")  # G... address that receives payments
# Optional. Only needed for automatic refunds (the bot signs refund payments).
MERCHANT_SECRET = os.getenv("MERCHANT_SECRET", "")
HORIZON_URL = os.getenv("HORIZON_URL", "https://horizon-testnet.stellar.org")

# Price per signal. ASSET_CODE "XLM" = native lumens; otherwise set ASSET_ISSUER too (e.g. USDC).
PRICE = os.getenv("PRICE", "1")
ASSET_CODE = os.getenv("ASSET_CODE", "XLM")
ASSET_ISSUER = os.getenv("ASSET_ISSUER", "")

DB_PATH = os.getenv("DB_PATH", "signalpay.db")
POLL_SECONDS = int(os.getenv("POLL_SECONDS", "5"))
ORDER_TTL_MINUTES = int(os.getenv("ORDER_TTL_MINUTES", "30"))

SYMBOLS = ["BTC", "ETH", "BNB"]
MEMO_PREFIX = "SP"

# How long a signal stays open before it is scored on-chain (seconds). 86400 = daily.
SIGNAL_HORIZON_SECONDS = int(os.getenv("SIGNAL_HORIZON_SECONDS", "86400"))
PRICE_SCALE = 10**8
