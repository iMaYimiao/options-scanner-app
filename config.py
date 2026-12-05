from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

# Data source switch: "tiger" (primary) | "yfinance" (fallback)
DATA_SOURCE = os.getenv("DATA_SOURCE", "tiger").lower().strip()

# Days-to-expiry buckets to scan: 周 / 双周 / 月 / 45 / 双月 / 季 / 半年 / 年
DTE_BUCKETS = [7, 14, 30, 45, 60, 90, 180, 365]
DTE_TOLERANCE = 7  # accept expiries within ±N days of each bucket (longer tenors more lenient)

# Chinese labels for the DTE chips
DTE_LABELS = {
    7: "1周",
    14: "2周",
    30: "1月",
    45: "45天",
    60: "2月",
    90: "3月",
    180: "半年",
    365: "1年",
}

# Default UI filter values
DEFAULT_MAX_DELTA = 0.30
DEFAULT_MIN_OI = 100
DEFAULT_MIN_ANNUALIZED = 0.05

# Default sort: "safe_yield" = filter by max_delta first, then sort annualized desc
DEFAULT_SORT = "safe_yield"

# Data quality filters (applied at scrape time AND display time)
MIN_STRIKE_RATIO = 0.50   # strike must be >= 50% of spot (exclude deep OTM trash)
MAX_STRIKE_RATIO = 1.05   # strike must be <= 105% of spot (exclude deep ITM)
MIN_BID = 0.05            # require real bid (no $0.00 bids)
MIN_MID = 0.05            # premium must be >= 5 cents
MAX_IV = 3.0              # IV cap at 300% (anything higher is model artifact)

# For yfinance fallback only (Tiger returns greeks directly)
RISK_FREE_RATE = 0.045

DATA_DIR = "data"
WATCHLIST_PATH = Path(__file__).parent / "watchlist.json"

# --- Tiger OpenAPI config (read from .env) ---
TIGER_PRIVATE_KEY_PATH = os.getenv("TIGER_PRIVATE_KEY_PATH", "").strip()
TIGER_ID = os.getenv("TIGER_ID", "").strip()
TIGER_ACCOUNT = os.getenv("TIGER_ACCOUNT", "").strip()
TIGER_LICENSE = os.getenv("TIGER_LICENSE", "TBHK").strip()
TIGER_QUOTE_TYPE = os.getenv("TIGER_QUOTE_TYPE", "delayed").strip().lower()


def tiger_configured() -> bool:
    return all([TIGER_PRIVATE_KEY_PATH, TIGER_ID, TIGER_ACCOUNT]) and Path(
        TIGER_PRIVATE_KEY_PATH
    ).exists()
