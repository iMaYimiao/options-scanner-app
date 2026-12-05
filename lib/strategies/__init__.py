"""Sell-options strategy implementations."""
from __future__ import annotations

from .base import Strategy, StrategyContext
from .credit_spread import BearCallSpread, BullPutSpread
from .covered_call import CoveredCall
from .csp import CashSecuredPut

# Registry: name → strategy instance
ALL_STRATEGIES: dict[str, Strategy] = {
    s.name: s for s in [
        CashSecuredPut(),
        CoveredCall(),
        BullPutSpread(),
        BearCallSpread(),
    ]
}


def get_strategy(name: str) -> Strategy:
    s = ALL_STRATEGIES.get(name)
    if s is None:
        raise ValueError(f"Unknown strategy: {name!r}. Known: {list(ALL_STRATEGIES)}")
    return s


__all__ = [
    "Strategy",
    "StrategyContext",
    "CashSecuredPut",
    "CoveredCall",
    "BullPutSpread",
    "BearCallSpread",
    "ALL_STRATEGIES",
    "get_strategy",
]
