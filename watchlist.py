"""User-managed watchlist persisted to watchlist.json."""
from __future__ import annotations

import json
import re
from pathlib import Path

from config import WATCHLIST_PATH

_TICKER_RE = re.compile(r"^[A-Z]{1,5}$")


def _read() -> list[str]:
    p = Path(WATCHLIST_PATH)
    if not p.exists():
        return []
    try:
        data = json.loads(p.read_text())
        if isinstance(data, list):
            return [str(t).upper() for t in data if isinstance(t, str)]
    except Exception:
        pass
    return []


def _write(items: list[str]) -> None:
    p = Path(WATCHLIST_PATH)
    p.write_text(json.dumps(items, ensure_ascii=False, indent=2))


def load_watchlist() -> list[str]:
    return _read()


def is_valid_ticker(t: str) -> bool:
    return bool(_TICKER_RE.match((t or "").strip().upper()))


def add_to_watchlist(ticker: str) -> list[str]:
    t = (ticker or "").strip().upper()
    if not is_valid_ticker(t):
        raise ValueError(f"非法 ticker: {ticker!r}（要求 1-5 位字母）")
    items = _read()
    if t not in items:
        items.append(t)
        _write(items)
    return items


def remove_from_watchlist(ticker: str) -> list[str]:
    t = (ticker or "").strip().upper()
    items = [x for x in _read() if x != t]
    _write(items)
    return items
