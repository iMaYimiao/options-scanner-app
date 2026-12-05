"""Unified data-source layer.

Public API:
    fetch_chains(tickers, dte_buckets, strategy='csp', progress_cb=None) -> pd.DataFrame
"""
from __future__ import annotations

import math
import time
from datetime import date, datetime
from typing import Callable

import pandas as pd

from config import (
    DATA_SOURCE,
    DTE_TOLERANCE,
    MAX_IV,
    MAX_STRIKE_RATIO,
    MIN_BID,
    MIN_MID,
    MIN_STRIKE_RATIO,
    RISK_FREE_RATE,
)
from lib.strategies import get_strategy


ProgressCB = Callable[[str, int, int], None]  # (ticker, idx, total)


def _quality_ok(spot: float, strike: float, mid: float, bid: float, iv: float) -> bool:
    if strike < spot * MIN_STRIKE_RATIO or strike > spot * MAX_STRIKE_RATIO:
        return False
    if bid < MIN_BID:
        return False
    if mid < MIN_MID:
        return False
    if iv > MAX_IV:
        return False
    return True


# Side-aware strike windows. PUTs sell mostly OTM (strike < spot); CALLs sell
# mostly OTM (strike > spot). Sharing the same band cuts off legitimate
# opportunities on the "right" side.
_STRIKE_WINDOWS = {
    "put":  (0.50, 1.05),    # 50% below spot up to slightly ITM
    "call": (0.95, 1.50),    # slightly ITM up to 50% above spot
    "both": (0.50, 1.50),    # full window for spreads
}


def fetch_chains(
    tickers: list[str],
    dte_buckets: list[int],
    strategy: str = "csp",
    progress_cb: ProgressCB | None = None,
) -> pd.DataFrame:
    """Scan option chains for the given tickers + strategy + DTE buckets.

    strategy: 'csp' / 'covered_call' / 'bull_put_spread' / 'bear_call_spread'
    """
    strat = get_strategy(strategy)
    if DATA_SOURCE == "tiger":
        return _fetch_tiger(tickers, dte_buckets, strat, progress_cb)
    return _fetch_yfinance(tickers, dte_buckets, strat, progress_cb)


# ---------------- Tiger path ----------------

def _fetch_tiger(
    tickers: list[str],
    dte_buckets: list[int],
    strategy,
    progress_cb: ProgressCB | None,
) -> pd.DataFrame:
    from tiger_client import (
        fetch_expirations,
        fetch_option_chain,
        fetch_spot_price,
    )
    from lib.strategies import StrategyContext

    all_rows: list[dict] = []
    total = len(tickers)
    for idx, tk in enumerate(tickers, 1):
        if progress_cb:
            progress_cb(tk, idx, total)
        spot = fetch_spot_price(tk)
        if spot is None or spot <= 0:
            print(f"  [{tk}] skip: no spot")
            continue
        exps = fetch_expirations(tk)
        picked = _pick_expiries(exps, dte_buckets)
        if not picked:
            print(f"  [{tk}] skip: no expiries in DTE buckets")
            continue
        rows_for_ticker = 0
        for exp, _dte, bucket in picked:
            chain = fetch_option_chain(tk, exp, side=strategy.chain_side)
            if chain.empty:
                continue
            chain = _filter_quality(chain, spot, side=strategy.chain_side)
            if chain.empty:
                continue
            ctx = StrategyContext(
                ticker=tk, spot=spot, expiry=exp, dte=int(_dte), bucket=int(bucket),
            )
            opp_rows = strategy.build_rows(ctx, chain)
            all_rows.extend(opp_rows)
            rows_for_ticker += len(opp_rows)
        print(f"  [{tk}] ok: {rows_for_ticker} rows, spot=${spot:.2f}")
        time.sleep(0.15)
    return pd.DataFrame(all_rows)


def _filter_quality(
    chain: pd.DataFrame, spot: float, side: str = "put"
) -> pd.DataFrame:
    """Drop garbage rows (deep-OTM penny, zero-bid, model-artifact IV).

    Strike bounds depend on `side`: PUTs and CALLs sell OTM on opposite ends.
    """
    if chain.empty:
        return chain
    lo, hi = _STRIKE_WINDOWS.get(side.lower(), _STRIKE_WINDOWS["put"])
    return chain[
        (chain["strike"] >= spot * lo)
        & (chain["strike"] <= spot * hi)
        & (chain["bid"] >= MIN_BID)
        & (chain["mid"] >= MIN_MID)
        & (chain["iv"] <= MAX_IV)
        & (chain["delta"].abs() > 0.001)
    ].copy()


# ---------------- yfinance fallback ----------------

def _fetch_yfinance(
    tickers: list[str],
    dte_buckets: list[int],
    strategy,
    progress_cb: ProgressCB | None,
) -> pd.DataFrame:
    """yfinance fallback. Currently only supports CSP (PUT side)."""
    if strategy.name != "csp":
        print(
            f"[yfinance fallback] strategy {strategy.name!r} not supported, "
            f"only csp. Skipping."
        )
        return pd.DataFrame()

    import yfinance as yf
    from greeks import bs_delta_put
    from lib.strategies import StrategyContext

    def _f(v) -> float:
        try:
            if v is None:
                return 0.0
            x = float(v)
            return 0.0 if math.isnan(x) else x
        except (TypeError, ValueError):
            return 0.0

    def _i(v) -> int:
        return int(_f(v))

    all_rows: list[dict] = []
    for idx, tk in enumerate(tickers, 1):
        if progress_cb:
            progress_cb(tk, idx, len(tickers))
        try:
            t = yf.Ticker(tk)
            spot = None
            try:
                fi = t.fast_info
                spot = float(getattr(fi, "last_price", 0) or 0) or None
            except Exception:
                pass
            if not spot:
                hist = t.history(period="1d")
                if not hist.empty:
                    spot = float(hist["Close"].iloc[-1])
            if not spot or spot <= 0:
                continue
            picked = _pick_expiries(list(t.options or []), dte_buckets)
            for exp, dte, bucket in picked:
                try:
                    chain = t.option_chain(exp)
                except Exception:
                    continue
                puts = chain.puts
                if puts is None or puts.empty:
                    continue
                T = max(dte, 1) / 365.0
                rows = []
                for _, row in puts.iterrows():
                    strike = _f(row.get("strike"))
                    bid = _f(row.get("bid"))
                    ask = _f(row.get("ask"))
                    last = _f(row.get("lastPrice"))
                    iv = _f(row.get("impliedVolatility"))
                    if strike <= 0:
                        continue
                    if bid > 0 and ask > 0:
                        mid = (bid + ask) / 2.0
                        spread = ask - bid
                    elif last > 0:
                        mid, spread = last, 0.0
                    else:
                        continue
                    if not _quality_ok(spot, strike, mid, bid, iv):
                        continue
                    delta = bs_delta_put(spot, strike, T, RISK_FREE_RATE, iv) if iv > 0 else 0.0
                    if abs(delta) < 0.001:
                        continue
                    rows.append({
                        "expiry": exp, "dte": dte, "side": "PUT",
                        "strike": strike, "bid": bid, "ask": ask,
                        "mid": mid, "spread": spread, "iv": iv,
                        "delta": delta, "oi": _i(row.get("openInterest")),
                        "volume": _i(row.get("volume")),
                    })
                if not rows:
                    continue
                ctx = StrategyContext(tk, spot, exp, dte, bucket)
                opp_rows = strategy.build_rows(ctx, pd.DataFrame(rows))
                all_rows.extend(opp_rows)
        except Exception as e:
            print(f"  [{tk}] yfinance fail: {e}")
        time.sleep(0.4)
    return pd.DataFrame(all_rows)


# ---------------- shared ----------------

def _pick_expiries(all_expiries: list[str], buckets: list[int]) -> list[tuple[str, int, int]]:
    today = date.today()
    picked: dict[int, tuple[str, int, int]] = {}
    for exp in all_expiries:
        try:
            d = datetime.strptime(exp, "%Y-%m-%d").date()
        except ValueError:
            continue
        dte = (d - today).days
        if dte <= 0:
            continue
        for target in buckets:
            tol = max(DTE_TOLERANCE, int(target * 0.15))
            if abs(dte - target) <= tol:
                cur = picked.get(target)
                if cur is None or abs(dte - target) < abs(cur[1] - target):
                    picked[target] = (exp, dte, target)
    return list(picked.values())
