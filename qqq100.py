"""NASDAQ-100 (QQQ ETF) constituents.

Snapshot from public sources (Wikipedia / Invesco). Update this list when
NASDAQ rebalances (typically annually in December plus mid-year tweaks).
"""

QQQ100: list[str] = [
    "AAPL", "MSFT", "NVDA", "AMZN", "META", "AVGO", "GOOGL", "GOOG", "TSLA",
    "COST", "NFLX", "TMUS", "ADBE", "PEP", "CSCO", "AMD", "LIN", "INTU",
    "QCOM", "TXN", "ISRG", "BKNG", "AMGN", "CMCSA", "AMAT", "HON", "PANW",
    "VRTX", "ADP", "GILD", "ADI", "MU", "LRCX", "REGN", "MELI", "SBUX",
    "PYPL", "KLAC", "MDLZ", "SNPS", "CDNS", "CRWD", "MAR", "CTAS", "ORLY",
    "ASML", "PDD", "ABNB", "CEG", "FTNT", "ROP", "MRVL", "DASH", "CHTR",
    "ADSK", "WDAY", "PCAR", "MNST", "NXPI", "PAYX", "ROST", "AEP", "FANG",
    "FAST", "ODFL", "KDP", "EA", "VRSK", "CTSH", "EXC", "KHC", "GEHC",
    "BKR", "TTD", "LULU", "CCEP", "DDOG", "XEL", "AZN", "CSGP", "IDXX",
    "TEAM", "ON", "ZS", "CDW", "ANSS", "DXCM", "TTWO", "BIIB", "MDB",
    "WBD", "GFS", "ARM", "MSTR", "PLTR", "APP", "AXON", "LIN",
]


def get_qqq100() -> list[str]:
    """Return deduplicated, uppercased QQQ100 list."""
    seen = []
    out = []
    for t in QQQ100:
        u = t.strip().upper()
        if u and u not in seen:
            seen.append(u)
            out.append(u)
    return out
