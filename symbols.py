"""US-symbol search index, populated from Tiger's `get_symbol_names('US')`.

Keeps a local cache (`us_symbols.json`) so the search box doesn't hit the
network on every keystroke.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

CACHE_PATH = Path(__file__).parent / "us_symbols.json"

# Words in a company name that strongly indicate an ETF / ETN / leveraged
# product. We're scanning for opportunities to write puts on real companies,
# so these get filtered out by default.
ETF_BLACKLIST_KEYWORDS = [
    "ETF", "ETN", "Leveraged", "Inverse", "Bull", "Bear",
    "2X", "3X", "1X", "Ultra", "UltraShort", "UltraPro",
    "Daily", "MicroSectors", "ProShares", "Direxion",
    "iShares", "Invesco", "Vanguard", "SPDR", "WisdomTree",
    "Trust ETF", "Exchange Traded", "Index Fund", "Fund Inc",
]
_BLACKLIST_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in ETF_BLACKLIST_KEYWORDS) + r")\b",
    re.IGNORECASE,
)


def is_company_stock(name: str) -> bool:
    """Return True if the listed name looks like a real company (not an ETF/ETN)."""
    if not name:
        return True  # unknown name → don't aggressively filter
    return _BLACKLIST_RE.search(name) is None


def cache_age_days() -> float | None:
    if not CACHE_PATH.exists():
        return None
    age = datetime.now().timestamp() - CACHE_PATH.stat().st_mtime
    return age / 86400.0


def load_symbols() -> list[dict]:
    if not CACHE_PATH.exists():
        return []
    try:
        data = json.loads(CACHE_PATH.read_text())
        if isinstance(data, list):
            return data
    except Exception:
        pass
    return []


def refresh_symbols() -> int:
    """Pull symbol list from Tiger and store. Returns count."""
    from tiger_client import get_quote_client

    qc = get_quote_client()
    raw = qc.get_symbol_names(market="US")
    items = []
    seen = set()
    for entry in raw:
        if isinstance(entry, (list, tuple)) and len(entry) >= 2:
            sym, name = str(entry[0]).strip().upper(), str(entry[1]).strip()
        elif isinstance(entry, str):
            sym, name = entry.strip().upper(), ""
        else:
            continue
        if not sym or sym in seen:
            continue
        # Skip indices and special markers (we only sell options on stocks/ETFs)
        if sym.startswith("."):
            continue
        seen.add(sym)
        items.append({"ticker": sym, "name": name})
    CACHE_PATH.write_text(json.dumps(items, ensure_ascii=False))
    return len(items)


def search_symbols(keyword: str, limit: int = 12, exclude_etf: bool = True) -> list[dict]:
    """Fuzzy search on ticker prefix + name substring.

    exclude_etf: if True, drop symbols whose name matches the ETF/ETN blacklist
    (leveraged products, fund issuers, etc.). Recommended for the watchlist UI
    where the user wants company stocks.
    """
    kw = (keyword or "").strip().upper()
    if not kw:
        return []
    items = load_symbols()
    if not items:
        return []
    if exclude_etf:
        items = [it for it in items if is_company_stock(it.get("name", ""))]
    exact = []
    prefix = []
    name_start = []
    name_sub = []
    for it in items:
        tk = it["ticker"]
        nm = it.get("name", "")
        nm_u = nm.upper()
        if tk == kw:
            exact.append(it)
        elif tk.startswith(kw):
            prefix.append(it)
        elif any(w.startswith(kw) for w in nm_u.split()):
            name_start.append(it)
        elif kw in nm_u:
            name_sub.append(it)
    prefix.sort(key=lambda x: len(x["ticker"]))
    out = exact + prefix + name_start + name_sub
    return out[:limit]


def is_known_ticker(ticker: str) -> bool:
    t = (ticker or "").strip().upper()
    if not t:
        return False
    return any(it["ticker"] == t for it in load_symbols())
