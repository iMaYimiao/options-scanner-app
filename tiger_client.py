"""Tiger OpenAPI wrapper.

Authenticates with the user's RSA private key + tiger_id + account, exposes
helpers that return option-chain data in our project-wide schema.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from datetime import date, datetime
from functools import lru_cache

import pandas as pd

from config import (
    TIGER_ACCOUNT,
    TIGER_ID,
    TIGER_LICENSE,
    TIGER_PRIVATE_KEY_PATH,
    tiger_configured,
)


class TigerNotConfigured(RuntimeError):
    pass


class _RateLimiter:
    """Sliding-window rate limiter: at most `max_calls` in `period` seconds."""

    def __init__(self, max_calls: int, period: float):
        self.max_calls = max_calls
        self.period = period
        self._calls: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> None:
        with self._lock:
            now = time.monotonic()
            while self._calls and now - self._calls[0] >= self.period:
                self._calls.popleft()
            if len(self._calls) >= self.max_calls:
                wait = self.period - (now - self._calls[0]) + 0.05
                if wait > 0:
                    time.sleep(wait)
                now = time.monotonic()
                while self._calls and now - self._calls[0] >= self.period:
                    self._calls.popleft()
            self._calls.append(time.monotonic())


# Tiger limit: 60 option_chain calls per minute. Cap at 55 for safety margin.
_OPTION_CHAIN_LIMITER = _RateLimiter(max_calls=55, period=60.0)


@lru_cache(maxsize=1)
def get_quote_client():
    """Build (and cache) a tigeropen QuoteClient."""
    if not tiger_configured():
        raise TigerNotConfigured(
            "老虎 API 未配置。请检查 .env 文件里的 TIGER_PRIVATE_KEY_PATH / "
            "TIGER_ID / TIGER_ACCOUNT，并确认私钥文件存在。"
        )
    # Imports here so module loads even when tigeropen isn't installed yet.
    from tigeropen.common.util.signature_utils import read_private_key
    from tigeropen.quote.quote_client import QuoteClient
    from tigeropen.tiger_open_config import TigerOpenClientConfig

    cfg = TigerOpenClientConfig()
    cfg.private_key = read_private_key(TIGER_PRIVATE_KEY_PATH)
    cfg.tiger_id = TIGER_ID
    cfg.account = TIGER_ACCOUNT
    cfg.license = TIGER_LICENSE
    return QuoteClient(cfg)


def fetch_spot_price(symbol: str) -> float | None:
    try:
        qc = get_quote_client()
        df = qc.get_stock_briefs([symbol])
        if df is None or df.empty:
            return None
        row = df.iloc[0]
        for col in ("latest_price", "pre_close", "open_price"):
            v = row.get(col) if col in row.index else None
            if v is not None and pd.notna(v) and float(v) > 0:
                return float(v)
    except Exception as e:
        print(f"  [tiger] spot {symbol} fail: {e}")
    return None


def fetch_expirations(symbol: str) -> list[str]:
    """Return ISO-date strings for available option expirations."""
    try:
        qc = get_quote_client()
        df = qc.get_option_expirations(symbols=[symbol])
        if df is None or df.empty:
            return []
        out: list[str] = []
        for _, row in df.iterrows():
            d = row.get("date") or row.get("expiry")
            if d is None:
                continue
            if isinstance(d, (int, float)):
                # ms epoch
                out.append(datetime.utcfromtimestamp(int(d) / 1000).strftime("%Y-%m-%d"))
            else:
                s = str(d)[:10]
                try:
                    datetime.strptime(s, "%Y-%m-%d")
                    out.append(s)
                except ValueError:
                    continue
        return sorted(set(out))
    except Exception as e:
        print(f"  [tiger] expirations {symbol} fail: {e}")
        return []


def _to_iso(ts) -> str:
    if isinstance(ts, (int, float)):
        return datetime.utcfromtimestamp(int(ts) / 1000).strftime("%Y-%m-%d")
    return str(ts)[:10]


def fetch_option_chain(
    symbol: str, expiry: str, side: str = "put", _retry: int = 1
) -> pd.DataFrame:
    """Fetch option chain for one expiry, with Greeks.

    side: 'put' / 'call' / 'both'

    Returns a DataFrame with columns aligned to our project schema, plus a
    `side` column when side='both'.
    """
    side_norm = side.lower().strip()
    if side_norm not in ("put", "call", "both"):
        raise ValueError(f"side must be put/call/both, got {side!r}")

    _OPTION_CHAIN_LIMITER.acquire()
    try:
        qc = get_quote_client()
        df = qc.get_option_chain(symbol, expiry, return_greek_value=True)
    except Exception as e:
        msg = str(e)
        if "rate limit" in msg.lower() and _retry > 0:
            time.sleep(2.0)
            return fetch_option_chain(symbol, expiry, side=side, _retry=_retry - 1)
        print(f"  [tiger] chain {symbol}@{expiry} ({side_norm}) fail: {e}")
        return pd.DataFrame()

    if df is None or df.empty:
        return pd.DataFrame()

    side_col = df.get("put_call")
    if side_col is None:
        return pd.DataFrame()
    side_upper = side_col.astype(str).str.upper()
    if side_norm == "put":
        chain = df[side_upper == "PUT"].copy()
    elif side_norm == "call":
        chain = df[side_upper == "CALL"].copy()
    else:
        chain = df[side_upper.isin(["PUT", "CALL"])].copy()
    if chain.empty:
        return pd.DataFrame()

    today = date.today()
    exp_d = datetime.strptime(expiry, "%Y-%m-%d").date()
    dte = (exp_d - today).days

    rows = []
    for _, r in chain.iterrows():
        strike = _f(r.get("strike"))
        bid = _f(r.get("bid_price"))
        ask = _f(r.get("ask_price"))
        last = _f(r.get("latest_price"))
        iv = _f(r.get("implied_vol"))
        delta = _f(r.get("delta"))
        oi = _i(r.get("open_interest"))
        vol = _i(r.get("volume"))
        contract_side = str(r.get("put_call") or "").upper()
        if strike <= 0:
            continue
        if bid > 0 and ask > 0:
            mid = (bid + ask) / 2.0
            spread = ask - bid
        elif last > 0:
            mid = last
            spread = 0.0
        else:
            continue
        if mid <= 0:
            continue
        row_data = {
            "expiry": expiry,
            "dte": dte,
            "side": contract_side,
            "strike": strike,
            "bid": bid,
            "ask": ask,
            "mid": mid,
            "spread": spread,
            "iv": iv,
            "delta": delta,
            "oi": oi,
            "volume": vol,
        }
        rows.append(row_data)
    return pd.DataFrame(rows)


def fetch_option_chain_puts(symbol: str, expiry: str) -> pd.DataFrame:
    """Backwards-compatible alias for legacy call sites."""
    return fetch_option_chain(symbol, expiry, side="put")


def fetch_option_chain_calls(symbol: str, expiry: str) -> pd.DataFrame:
    return fetch_option_chain(symbol, expiry, side="call")


def _f(v) -> float:
    try:
        if v is None:
            return 0.0
        x = float(v)
        if pd.isna(x):
            return 0.0
        return x
    except (TypeError, ValueError):
        return 0.0


def _i(v) -> int:
    return int(_f(v))
