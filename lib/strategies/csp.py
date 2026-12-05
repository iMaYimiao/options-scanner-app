"""Cash-Secured Put strategy.

User obligation: 承诺以行权价 strike 接 100 股股票.
Income: 立即收到保险费 mid × 100.
Capital lock-up: strike × 100 cash.
Risk on assignment: 持有 100 股股票，成本 = strike − mid（即接货成本）.
"""
from __future__ import annotations

import pandas as pd

from .base import Strategy, StrategyContext


class CashSecuredPut(Strategy):
    name = "csp"
    display_name = "现金担保卖看跌"
    chain_side = "put"

    def build_rows(self, ctx: StrategyContext, chain: pd.DataFrame) -> list[dict]:
        if chain.empty or ctx.spot <= 0:
            return []
        rows: list[dict] = []
        for _, r in chain.iterrows():
            strike = float(r["strike"])
            mid = float(r["mid"])
            delta = float(r["delta"])
            if abs(delta) < 0.001:
                continue  # broken Greeks
            dte = max(int(r["dte"]), 1)
            annualized = (mid / strike) * (365.0 / dte)
            cash_required = round(strike * 100.0, 2)
            cost_basis = round(strike - mid, 2)
            cost_basis_vs_spot = round(
                (cost_basis - ctx.spot) / ctx.spot, 4
            ) if ctx.spot else 0.0
            row = self.common_fields(
                ctx,
                strategy=self.name,
                strike=round(strike, 2),
                bid=round(float(r["bid"]), 2),
                ask=round(float(r["ask"]), 2),
                mid=round(mid, 2),
                spread=round(float(r["spread"]), 2),
                iv=round(float(r["iv"]), 4),
                delta=round(delta, 4),
                prob_assign=round(abs(delta), 4),
                annualized=round(annualized, 4),
                cash_required=cash_required,
                cost_basis=cost_basis,
                cost_basis_vs_spot=cost_basis_vs_spot,
                breakeven=cost_basis,
                premium_total=round(mid * 100.0, 2),
                oi=int(r["oi"]),
                volume=int(r["volume"]),
            )
            rows.append(row)
        return rows
