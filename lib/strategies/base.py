"""Strategy abstraction.

Each strategy turns "ticker + spot + option chain" into a list of normalized
opportunity rows that the UI can render uniformly.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

import pandas as pd


@dataclass
class StrategyContext:
    """Inputs every strategy receives for one (ticker, expiry) pair."""

    ticker: str
    spot: float
    expiry: str   # YYYY-MM-DD
    dte: int
    bucket: int


class Strategy(ABC):
    """Abstract sell-options strategy.

    Subclasses declare:
      - name: machine id (csp / covered_call / bull_put_spread / bear_call_spread)
      - display_name: 中文人类可读
      - chain_side: which option side to fetch ('put' / 'call' / 'both')

    And implement build_rows().
    """

    name: str = ""
    display_name: str = ""
    chain_side: str = "put"   # 'put' | 'call' | 'both'

    @abstractmethod
    def build_rows(self, ctx: StrategyContext, chain: pd.DataFrame) -> list[dict]:
        """Take normalized chain rows for one expiry → opportunity rows."""
        raise NotImplementedError

    @staticmethod
    def common_fields(ctx: StrategyContext, **extras) -> dict:
        return {
            "strategy": extras.pop("strategy", None),
            "ticker": ctx.ticker,
            "spot": round(ctx.spot, 2),
            "expiry": ctx.expiry,
            "dte": ctx.dte,
            "bucket": ctx.bucket,
            **extras,
        }
