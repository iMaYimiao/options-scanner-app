"""Credit Spread strategies (bull put spread / bear call spread).

Both are 2-leg "vertical credit spreads" — sell one leg + buy a further-OTM
leg to cap the maximum loss.

Bull Put Spread (看涨/中性观点):
  - Sell HIGH-strike PUT (collect premium)
  - Buy LOW-strike PUT (cap downside)
  - Max profit = net_premium
  - Max loss = (short_strike − long_strike) − net_premium  (= width − net_premium)

Bear Call Spread (看跌/中性观点):
  - Sell LOW-strike CALL
  - Buy HIGH-strike CALL
  - Max profit = net_premium
  - Max loss = (long_strike − short_strike) − net_premium
"""
from __future__ import annotations

import pandas as pd

from .base import Strategy, StrategyContext


# Width as a % of spot (e.g. 0.025 = 2.5% of spot, ~$5 on a $200 stock).
# Spreads narrower than this aren't worth the commission.
_DEFAULT_WIDTH_PCT_RANGE = (0.02, 0.05)
# Maximum |delta| for the "short" leg (the one we sell)
_DEFAULT_SHORT_DELTA_MAX = 0.35
_DEFAULT_SHORT_DELTA_MIN = 0.10


def _pick_short_strikes(chain: pd.DataFrame, side: str) -> pd.DataFrame:
    """Pick reasonable 'short' leg candidates based on Delta band."""
    if chain.empty:
        return chain
    abs_d = chain["delta"].abs()
    candidates = chain[
        (abs_d >= _DEFAULT_SHORT_DELTA_MIN)
        & (abs_d <= _DEFAULT_SHORT_DELTA_MAX)
    ].copy()
    return candidates


def _pair_with_long_leg(
    chain: pd.DataFrame, short_row: pd.Series, side: str, spot: float
) -> pd.Series | None:
    """Pick the long leg further OTM, ~2-5% of spot away from the short strike."""
    short_strike = float(short_row["strike"])
    width_min = spot * _DEFAULT_WIDTH_PCT_RANGE[0]
    width_max = spot * _DEFAULT_WIDTH_PCT_RANGE[1]
    if side == "put":
        # Long leg has LOWER strike than short
        candidates = chain[
            (chain["strike"] < short_strike - width_min)
            & (chain["strike"] >= short_strike - width_max)
        ]
    else:  # call
        candidates = chain[
            (chain["strike"] > short_strike + width_min)
            & (chain["strike"] <= short_strike + width_max)
        ]
    if candidates.empty:
        return None
    # Prefer the one closest to a 2.5% width
    target_width = spot * 0.025
    if side == "put":
        widths = (short_strike - candidates["strike"]).abs()
    else:
        widths = (candidates["strike"] - short_strike).abs()
    idx = (widths - target_width).abs().idxmin()
    return candidates.loc[idx]


class _SpreadStrategy(Strategy):
    """Common spread builder. Concrete subclasses fix `chain_side` + sign of width."""
    side: str = "put"   # 'put' for bull put spread, 'call' for bear call spread

    def build_rows(self, ctx: StrategyContext, chain: pd.DataFrame) -> list[dict]:
        if chain.empty or ctx.spot <= 0:
            return []
        # When chain_side='both', filter to the side we need
        if "side" in chain.columns:
            chain = chain[chain["side"].str.upper() == self.side.upper()].copy()
        # Sort by strike for stable pairing
        chain = chain.sort_values("strike").reset_index(drop=True)

        candidates = _pick_short_strikes(chain, self.side)
        if candidates.empty:
            return []

        rows: list[dict] = []
        for _, short_row in candidates.iterrows():
            long_row = _pair_with_long_leg(chain, short_row, self.side, ctx.spot)
            if long_row is None:
                continue
            short_mid = float(short_row["mid"])
            long_mid = float(long_row["mid"])
            net_premium = short_mid - long_mid
            if net_premium <= 0.05:
                continue
            short_strike = float(short_row["strike"])
            long_strike = float(long_row["strike"])
            width = abs(short_strike - long_strike)
            max_loss = (width - net_premium) * 100.0
            if max_loss <= 0:
                continue
            dte = max(int(short_row["dte"]), 1)
            # 年化 = 净保费 / 最大风险 × 365/DTE
            annualized = (net_premium * 100.0) / max_loss * (365.0 / dte)
            short_delta = float(short_row["delta"])
            prob_assign = abs(short_delta)

            row = self.common_fields(
                ctx,
                strategy=self.name,
                # Show short strike as the "headline" strike (与 CSP/CC 对齐)
                strike=round(short_strike, 2),
                short_strike=round(short_strike, 2),
                long_strike=round(long_strike, 2),
                spread_width=round(width, 2),
                bid=round(float(short_row["bid"]) - float(long_row["ask"]), 2),
                ask=round(float(short_row["ask"]) - float(long_row["bid"]), 2),
                mid=round(net_premium, 2),
                spread=round(
                    abs(float(short_row["spread"])) + abs(float(long_row["spread"])),
                    2,
                ),
                iv=round(float(short_row["iv"]), 4),
                delta=round(short_delta, 4),
                prob_assign=round(prob_assign, 4),
                annualized=round(annualized, 4),
                cash_required=round(max_loss, 2),
                # 价差策略的"接货成本"不适用；用 max_loss 表示
                cost_basis=round(short_strike - net_premium, 2),
                cost_basis_vs_spot=round(
                    ((short_strike - net_premium) - ctx.spot) / ctx.spot, 4
                ) if ctx.spot else 0.0,
                max_risk=round(max_loss, 2),
                max_profit=round(net_premium * 100.0, 2),
                breakeven=round(
                    short_strike - net_premium if self.side == "put"
                    else short_strike + net_premium,
                    2,
                ),
                premium_total=round(net_premium * 100.0, 2),
                oi=min(int(short_row["oi"]), int(long_row["oi"])),
                volume=min(int(short_row["volume"]), int(long_row["volume"])),
            )
            rows.append(row)
        return rows


class BullPutSpread(_SpreadStrategy):
    name = "bull_put_spread"
    display_name = "牛市看跌价差"
    chain_side = "put"
    side = "put"


class BearCallSpread(_SpreadStrategy):
    name = "bear_call_spread"
    display_name = "熊市看涨价差"
    chain_side = "call"
    side = "call"
