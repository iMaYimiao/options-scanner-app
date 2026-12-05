"""Pure business-logic functions used by both Vercel serverless and local dev server.

Each function returns a JSON-serializable dict/list. No HTTP framework
coupling here — the wrapper layers handle headers, auth, etc.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import DTE_BUCKETS  # noqa: E402

# Vercel serverless: filesystem is read-only EXCEPT /tmp (ephemeral, per-invocation).
# When VERCEL env var is set, route writable state (watchlist) to /tmp; reads
# fall back to bundled data/ for snapshot/symbols (read-only is fine there).
IS_VERCEL = bool(os.getenv("VERCEL"))
DATA_DIR = PROJECT_ROOT / "data"
WATCHLIST_DIR = (
    Path("/tmp/options-scanner/watchlists") if IS_VERCEL else (DATA_DIR / "watchlists")
)
TICKER_RE = re.compile(r"^[A-Z]{1,5}$")
ALLOWED_STRATEGIES = {"csp", "covered_call", "bull_put_spread", "bear_call_spread"}


# ============================================================
#                         SNAPSHOT
# ============================================================
def get_snapshot(strategy: str = "csp") -> dict:
    """Return latest snapshot for strategy, or empty if none exists."""
    if strategy not in ALLOWED_STRATEGIES:
        return {"error": "invalid_strategy", "allowed": sorted(ALLOWED_STRATEGIES)}
    files = sorted(DATA_DIR.glob(f"snapshot_{strategy}_*.json"))
    if not files:
        return {"strategy": strategy, "generated_at": None, "rows": []}
    payload = json.loads(files[-1].read_text())
    payload.setdefault("strategy", strategy)
    return payload


# ============================================================
#                      SYMBOLS SEARCH
# ============================================================
def search_symbols(query: str, limit: int = 10) -> list[dict]:
    """ETF-filtered symbol search."""
    from symbols import search_symbols as _search

    if not query or not isinstance(query, str):
        return []
    return [
        {"ticker": m["ticker"], "name": (m.get("name") or "")}
        for m in _search(query.strip(), limit=limit, exclude_etf=True)
    ]


# ============================================================
#                       REFRESH
# ============================================================
def trigger_refresh(
    strategy: str = "csp",
    tickers: list[str] | None = None,
    dte_buckets: list[int] | None = None,
) -> dict:
    """Run the scraper synchronously and return summary.

    On Vercel, scrape is disabled (function timeout 10-300s vs scrape 1-15min).
    Run `python scraper.py --strategy <s>` locally then re-deploy with new data.
    """
    if IS_VERCEL:
        return {
            "ok": False,
            "error": "refresh_disabled_on_vercel",
            "message": "在 Vercel 部署上不支持在线扫描（Tiger API 调用超 Vercel 函数超时上限）。请在本地跑 `python scraper.py --strategy <策略>` 后重新部署。",
        }

    if strategy not in ALLOWED_STRATEGIES:
        return {"ok": False, "error": "invalid_strategy"}

    if tickers is not None:
        if not isinstance(tickers, list) or not all(
            isinstance(t, str) and TICKER_RE.match(t) for t in tickers
        ):
            return {"ok": False, "error": "invalid_tickers"}
        tickers = [t.upper() for t in tickers]

    if dte_buckets is not None:
        if not isinstance(dte_buckets, list) or not all(
            isinstance(b, int) and b in DTE_BUCKETS for b in dte_buckets
        ):
            return {"ok": False, "error": "invalid_buckets"}

    # Lazy import (heavy deps)
    from scraper import run as scraper_run

    try:
        rc = scraper_run(
            tickers=tickers,
            dte_buckets=dte_buckets,
            strategy=strategy,
            incremental=bool(tickers),  # incremental if scoped, full overwrite otherwise
        )
    except Exception as e:
        return {"ok": False, "error": "scrape_failed", "message": str(e)[:200]}

    if rc != 0:
        return {"ok": False, "error": "scrape_no_data"}

    snapshot = get_snapshot(strategy)
    return {
        "ok": True,
        "strategy": strategy,
        "generated_at": snapshot.get("generated_at"),
        "rows_count": len(snapshot.get("rows", [])),
    }


# ============================================================
#                     WATCHLIST (admin role)
# ============================================================
def _watchlist_path(role: str) -> Path:
    WATCHLIST_DIR.mkdir(parents=True, exist_ok=True)
    return WATCHLIST_DIR / f"{role}.json"


def get_user_watchlist(role: str) -> list[str]:
    p = _watchlist_path(role)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text())
        if isinstance(data, list):
            return [str(t).upper() for t in data if isinstance(t, str) and TICKER_RE.match(t)]
    except Exception:
        pass
    return []


def _save_watchlist(role: str, items: list[str]) -> None:
    _watchlist_path(role).write_text(json.dumps(items, ensure_ascii=False, indent=2))


def add_user_watchlist(role: str, ticker: str) -> dict:
    t = (ticker or "").strip().upper()
    if not TICKER_RE.match(t):
        return {"ok": False, "error": "invalid_ticker"}
    items = get_user_watchlist(role)
    if t not in items:
        items.append(t)
        _save_watchlist(role, items)
    return {"ok": True, "watchlist": items}


def remove_user_watchlist(role: str, ticker: str) -> dict:
    t = (ticker or "").strip().upper()
    items = [x for x in get_user_watchlist(role) if x != t]
    _save_watchlist(role, items)
    return {"ok": True, "watchlist": items}
