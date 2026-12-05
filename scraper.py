"""Refresh option-chain snapshot. Uses Tiger by default; yfinance as fallback.

Run manually:
    python scraper.py                                # CSP full universe, all DTE
    python scraper.py --strategy covered_call        # 备兑卖 Call
    python scraper.py --strategy bull_put_spread     # 牛市看跌价差
    python scraper.py --strategy bear_call_spread    # 熊市看涨价差
    python scraper.py --tickers AAPL,MSFT --buckets 30,90
    python scraper.py --strategy all                 # 所有 4 个策略一次扫
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime

from config import DATA_SOURCE, DTE_BUCKETS
from data_source import fetch_chains
from lib.strategies import ALL_STRATEGIES
from qqq100 import get_qqq100
from storage import merge_snapshot, save_snapshot
from watchlist import load_watchlist


def build_universe(extra: list[str] | None = None) -> list[str]:
    universe = list(get_qqq100())
    seen = set(universe)
    for t in load_watchlist():
        if t not in seen:
            universe.append(t)
            seen.add(t)
    if extra:
        for t in extra:
            tu = t.strip().upper()
            if tu and tu not in seen:
                universe.append(tu)
                seen.add(tu)
    return universe


def run(
    tickers: list[str] | None = None,
    dte_buckets: list[int] | None = None,
    strategy: str = "csp",
    progress_cb=None,
    incremental: bool = False,
) -> int:
    """Scrape and save a snapshot for ONE strategy."""
    if not tickers:
        tickers = build_universe()
    if not dte_buckets:
        dte_buckets = list(DTE_BUCKETS)
    if strategy not in ALL_STRATEGIES:
        print(f"Unknown strategy: {strategy!r}. Known: {list(ALL_STRATEGIES)}")
        return 1
    print(f"== Scrape start {datetime.now().isoformat(timespec='seconds')} ==")
    print(
        f"Source: {DATA_SOURCE} | Strategy: {strategy} | "
        f"Tickers: {len(tickers)} | Buckets: {dte_buckets}"
    )
    df = fetch_chains(tickers, dte_buckets, strategy=strategy, progress_cb=progress_cb)
    if df.empty:
        print("No data scraped.")
        return 1
    df = df.sort_values("annualized", ascending=False).reset_index(drop=True)
    if incremental:
        path = merge_snapshot(
            df,
            strategy=strategy,
            scope_tickers=tickers,
            scope_buckets=dte_buckets,
        )
        print(f"Merged {len(df)} rows ({strategy}) -> {path}")
    else:
        path = save_snapshot(df, strategy=strategy)
        print(f"Saved {len(df)} rows ({strategy}) -> {path}")
    return 0


def run_all_strategies(
    tickers: list[str] | None = None,
    dte_buckets: list[int] | None = None,
    progress_cb=None,
    incremental: bool = False,
) -> int:
    """Sequentially scrape all strategies. Slow but full coverage."""
    rc = 0
    for name in ALL_STRATEGIES:
        print(f"\n{'='*60}\nStrategy: {name}\n{'='*60}")
        rc |= run(
            tickers=tickers,
            dte_buckets=dte_buckets,
            strategy=name,
            progress_cb=progress_cb,
            incremental=incremental,
        )
    return rc


def refresh_single(
    ticker: str,
    dte_buckets: list[int] | None = None,
    strategy: str = "csp",
) -> int:
    return run(
        tickers=[ticker.strip().upper()],
        dte_buckets=dte_buckets,
        strategy=strategy,
        incremental=True,
    )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tickers", help="Comma-separated tickers; default = QQQ100 + watchlist")
    ap.add_argument("--buckets", help="Comma-separated DTE buckets; default = all 8")
    ap.add_argument("--strategy", default="csp",
                    help=f"Strategy: {list(ALL_STRATEGIES)} or 'all'")
    ap.add_argument("--incremental", action="store_true",
                    help="Merge into latest snapshot instead of overwriting")
    args = ap.parse_args()
    tickers = None
    if args.tickers:
        tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
    buckets = None
    if args.buckets:
        buckets = [int(x.strip()) for x in args.buckets.split(",") if x.strip()]
    if args.strategy == "all":
        return run_all_strategies(tickers, buckets, incremental=args.incremental)
    return run(
        tickers=tickers, dte_buckets=buckets,
        strategy=args.strategy, incremental=args.incremental,
    )


if __name__ == "__main__":
    sys.exit(main())
