"""Covered Call strategy.

Pre-condition: 用户已经持有 100 股股票（这是"备兑"的前提）.
User obligation: 如果股价高于 strike，股票被以 strike 价格"叫走"（卖出）.
Income: 立即收到保险费 mid × 100.
"Capital" reference: spot × 100（已有持仓的当前市值）.
Risk: 上行被截断 = max(0, strike − spot)（机会成本）.
"""
from __future__ import annotations

import pandas as pd

from .base import Strategy, StrategyContext


class CoveredCall(Strategy):
    name = "covered_call"
    display_name = "备兑卖看涨"
    chain_side = "call"

    def build_rows(self, ctx: StrategyContext, chain: pd.DataFrame) -> list[dict]:
        if chain.empty or ctx.spot <= 0:
            return []
        rows: list[dict] = []
        for _, r in chain.iterrows():
            strike = float(r["strike"])
            mid = float(r["mid"])
            delta = float(r["delta"])
            if abs(delta) < 0.001:
                continue
            dte = max(int(r["dte"]), 1)
            # 年化收益用 spot 做分母（底仓市值），不是 strike
            annualized = (mid / ctx.spot) * (365.0 / dte)
            # 占用资金 = 持仓市值（您已经持有的股票）
            cash_reference = round(ctx.spot * 100.0, 2)
            # 上行被截断：股价超过 strike 后多出来的部分您拿不到
            upside_cap = round(strike - ctx.spot, 2)
            upside_cap_pct = round(upside_cap / ctx.spot, 4) if ctx.spot else 0.0
            # 总收益：保险费 + 股价升到 strike 的资本利得（如果被叫走）
            total_if_called = mid + max(0, strike - ctx.spot)
            total_if_called_pct = round(total_if_called / ctx.spot, 4) if ctx.spot else 0.0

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
                prob_assign=round(abs(delta), 4),  # 被叫走概率 ≈ |Δ|
                annualized=round(annualized, 4),
                cash_required=cash_reference,
                # CC 的"接货成本"概念不适用；用 upside_cap 表示风险/机会成本
                cost_basis=round(ctx.spot - mid, 2),    # 假设被叫走，净持仓成本
                cost_basis_vs_spot=0.0,
                upside_cap=upside_cap,                  # 卖叫走价 - 现价
                upside_cap_pct=upside_cap_pct,          # 同上百分比
                total_if_called=round(total_if_called, 2),
                total_if_called_pct=total_if_called_pct,
                breakeven=round(ctx.spot - mid, 2),    # 跌破此价才账面亏损
                premium_total=round(mid * 100.0, 2),
                oi=int(r["oi"]),
                volume=int(r["volume"]),
            )
            rows.append(row)
        return rows
