"""Snapshot persistence.

Snapshots are stored per strategy:
    data/snapshot_<strategy>_YYYY-MM-DD.json

For backwards compatibility, a missing strategy in load_latest() defaults to 'csp'
and falls back to legacy filename `snapshot_YYYY-MM-DD.json`.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from config import DATA_DIR


def _data_path() -> Path:
    p = Path(__file__).parent / DATA_DIR
    p.mkdir(exist_ok=True)
    return p


def _snapshot_path(strategy: str = "csp", today: str | None = None) -> Path:
    today = today or datetime.now().strftime("%Y-%m-%d")
    return _data_path() / f"snapshot_{strategy}_{today}.json"


def save_snapshot(df: pd.DataFrame, strategy: str = "csp") -> Path:
    """Overwrite today's snapshot for the given strategy."""
    path = _snapshot_path(strategy)
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "strategy": strategy,
        "rows": json.loads(df.to_json(orient="records")),
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    return path


def load_latest(strategy: str = "csp") -> tuple[pd.DataFrame, str | None]:
    """Load latest snapshot for the given strategy.

    Falls back to legacy snapshot_YYYY-MM-DD.json (Phase ≤4) when strategy=='csp'.
    """
    files = sorted(_data_path().glob(f"snapshot_{strategy}_*.json"))
    if not files and strategy == "csp":
        # Legacy fallback (no strategy in filename)
        files = sorted(
            f for f in _data_path().glob("snapshot_2*.json")
            if "_csp_" not in f.name and "_covered_call_" not in f.name
            and "_bull_put_spread_" not in f.name
            and "_bear_call_spread_" not in f.name
        )
    if not files:
        return pd.DataFrame(), None
    latest = files[-1]
    payload = json.loads(latest.read_text())
    df = pd.DataFrame(payload.get("rows", []))
    return df, payload.get("generated_at")


def merge_snapshot(
    new_df: pd.DataFrame,
    strategy: str = "csp",
    scope_tickers: list[str] | None = None,
    scope_buckets: list[int] | None = None,
) -> Path:
    """Merge `new_df` into the latest snapshot for `strategy`."""
    old_df, _ = load_latest(strategy)
    if old_df.empty:
        return save_snapshot(new_df, strategy=strategy)

    if "bucket" not in old_df.columns:
        old_df = old_df.copy()
        old_df["bucket"] = 0

    if scope_tickers is None and scope_buckets is None:
        merged = new_df
    else:
        if scope_tickers is not None:
            scope_tickers_u = [t.upper() for t in scope_tickers]
            in_scope_tickers = old_df["ticker"].isin(scope_tickers_u)
        else:
            in_scope_tickers = pd.Series([True] * len(old_df), index=old_df.index)
        if scope_buckets is not None:
            in_scope_buckets = old_df["bucket"].isin(scope_buckets)
        else:
            in_scope_buckets = pd.Series([True] * len(old_df), index=old_df.index)
        drop_mask = in_scope_tickers & in_scope_buckets
        keep = ~drop_mask
        merged = pd.concat([old_df[keep], new_df], ignore_index=True)
        cols = list(new_df.columns)
        for c in cols:
            if c not in merged.columns:
                merged[c] = None
        merged = merged[cols]

    if "annualized" in merged.columns:
        merged = merged.sort_values("annualized", ascending=False).reset_index(drop=True)
    return save_snapshot(merged, strategy=strategy)


def available_strategies() -> list[str]:
    """List strategy names that have at least one snapshot file."""
    seen = set()
    for f in _data_path().glob("snapshot_*_*.json"):
        parts = f.stem.split("_")
        if len(parts) >= 3:
            # snapshot_<strategy parts...>_<date>
            # date is at the end: 2026-05-25
            # strategy: parts[1] up to parts[-2]
            seen.add("_".join(parts[1:-1]))
    return sorted(seen)
