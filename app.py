"""Streamlit UI — Phase 5b-fix (修 icon 字面 + 对齐 mayimiao 文人风)."""
from __future__ import annotations

from datetime import datetime
from html import escape as h

import pandas as pd
import streamlit as st
from streamlit_searchbox import st_searchbox

from config import (
    DATA_SOURCE,
    DEFAULT_MAX_DELTA,
    DEFAULT_MIN_ANNUALIZED,
    DEFAULT_MIN_OI,
    DTE_BUCKETS,
    DTE_LABELS,
    MAX_IV,
    MIN_BID,
    MIN_MID,
    tiger_configured,
)
from lib.strategies import ALL_STRATEGIES
from qqq100 import get_qqq100
from storage import load_latest
from symbols import (
    cache_age_days,
    load_symbols,
    refresh_symbols,
    search_symbols,
)
from watchlist import (
    add_to_watchlist,
    load_watchlist,
    remove_from_watchlist,
)

st.set_page_config(page_title="卖期权机会扫描器", layout="wide")


# ============================================================
#                    INLINE SVG (Lucide 风)
# ============================================================
SVG_REFRESH = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" '
    'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" style="display:inline-block;vertical-align:-2px;">'
    '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8"/>'
    '<path d="M21 3v5h-5"/>'
    '<path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16"/>'
    '<path d="M8 16H3v5"/>'
    '</svg>'
)
SVG_TARGET = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" '
    'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" style="display:inline-block;vertical-align:-1px;margin-right:4px;">'
    '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>'
    '</svg>'
)
SVG_CLOCK = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" '
    'viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
    'stroke-linecap="round" stroke-linejoin="round" style="display:inline-block;vertical-align:-1px;margin-right:4px;">'
    '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>'
    '</svg>'
)


# ============================================================
#               STYLES (mayimiao 文人风)
# ============================================================
st.html(
    """
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,400;0,500;1,400&display=swap" rel="stylesheet">
    <style>
      @font-face {
        font-family: "AlibabaPuHuiTi3"; font-weight: 300; font-style: normal; font-display: swap;
        src: url("/app/static/fonts/AlibabaPuHuiTi-3-45-Light.woff2") format("woff2");
      }
      @font-face {
        font-family: "AlibabaPuHuiTi3"; font-weight: 400; font-style: normal; font-display: swap;
        src: url("/app/static/fonts/AlibabaPuHuiTi-3-55-Regular.woff2") format("woff2");
      }
      @font-face {
        font-family: "AlibabaPuHuiTi3"; font-weight: 500; font-style: normal; font-display: swap;
        src: url("/app/static/fonts/AlibabaPuHuiTi-3-65-Medium.woff2") format("woff2");
      }

      /* Self-hosted Material icon fonts (no Google CDN dependency).
         Streamlit internal components (expander chevron / sidebar collapse /
         selectbox dropdown / alert banners) all use these via ligature. */
      @font-face {
        font-family: "Material Symbols Outlined";
        font-weight: 100 700; font-style: normal; font-display: block;
        src: url("/app/static/fonts/material-symbols-outlined.woff2") format("woff2");
      }
      @font-face {
        font-family: "Material Symbols Rounded";
        font-weight: 100 700; font-style: normal; font-display: block;
        src: url("/app/static/fonts/material-symbols-rounded.woff2") format("woff2");
      }
      @font-face {
        font-family: "Material Icons";
        font-weight: normal; font-style: normal; font-display: block;
        src: url("/app/static/fonts/material-icons.woff2") format("woff2");
      }
      /* Class-based (Streamlit 用 class 选中 icon span) */
      .material-symbols-outlined,
      .material-symbols-rounded,
      .material-icons {
        font-feature-settings: 'liga';
        -webkit-font-feature-settings: 'liga';
        text-rendering: optimizeLegibility;
        line-height: 1;
      }

      :root {
        --bg: #FAFAF9;
        --bg-elevated: #F2EFE8;
        --bg-card: #FFFFFF;
        --bg-card-hover: #FDFBF8;
        --border: #E6E1D8;
        --border-gold: rgba(232, 126, 40, 0.25);
        --gold: #E87E28;
        --gold-soft: #CC6018;
        --gold-dim: #F09848;
        --gold-glow: rgba(232, 126, 40, 0.09);
        --text: #0C0A09;
        --text-soft: #3A3632;
        --text-dim: #6A6460;
        --text-faint: #9A9490;
        --good: #1e7a4d;
        --good-glow: rgba(34, 139, 87, 0.12);
        --warn: #b84a2a;
        --warn-glow: rgba(232, 126, 40, 0.12);
        --radius: 14px;
        --radius-lg: 20px;
        /* Cormorant for English; Chinese falls back to Alibaba/PingFang sans
           (NEVER serif — fixes "宋体 H1" issue). */
        --font-display: "Cormorant Garamond",
                        "AlibabaPuHuiTi3", "PingFang SC", "Hiragino Sans GB",
                        "Microsoft YaHei", -apple-system, BlinkMacSystemFont,
                        "Helvetica Neue", Arial, sans-serif;
        --font-sans: "AlibabaPuHuiTi3", "PingFang SC", "Hiragino Sans GB",
                     "Microsoft YaHei", -apple-system, BlinkMacSystemFont,
                     "Helvetica Neue", Arial, sans-serif;
      }

      /* ===== Global (cascade-friendly, no * wildcard) ===== */
      html, body { font-family: var(--font-sans); color: var(--text); }
      [data-testid="stAppViewContainer"] {
        font-family: var(--font-sans);
        background: var(--bg) !important;
      }

      /* ===== Streamlit text components — precise selectors only ===== */
      [data-testid="stHeading"],
      [data-testid="stHeading"] h1,
      [data-testid="stHeading"] h2,
      [data-testid="stHeading"] h3,
      [data-testid="stMarkdownContainer"],
      [data-testid="stMarkdownContainer"] p,
      [data-testid="stMarkdownContainer"] span,
      [data-testid="stMetricLabel"],
      [data-testid="stMetricValue"],
      [data-testid="stCaptionContainer"],
      .stButton > button,
      button[data-baseweb="tab"],
      input, textarea, select {
        font-family: var(--font-sans) !important;
      }
      [data-testid="stHeading"] h1 {
        font-family: var(--font-display) !important;
        font-weight: 500 !important;
        font-size: 2.4rem !important;
        letter-spacing: -0.01em;
        color: var(--text) !important;
        margin-bottom: .25rem !important;
      }
      h2, h3 { font-weight: 500 !important; color: var(--text) !important; }

      /* ===== KEEP Material Symbols / Material Icons font ===== */
      [data-testid="stIconMaterial"],
      .material-symbols-outlined,
      .material-symbols-rounded,
      .material-icons {
        font-family: "Material Symbols Outlined", "Material Icons" !important;
      }

      /* ===== Caption / subtitle ===== */
      [data-testid="stCaptionContainer"], small {
        color: var(--text-dim) !important;
      }

      /* ===== Buttons ===== */
      .stButton > button {
        border-radius: var(--radius) !important;
        font-weight: 500 !important;
        border: 1px solid var(--border) !important;
        transition: all .2s ease;
        letter-spacing: 0.04em;
      }
      .stButton > button:hover {
        border-color: var(--gold) !important;
        color: var(--gold-soft) !important;
        background: var(--gold-glow) !important;
      }
      .stButton > button[kind="primary"] {
        background: var(--gold) !important;
        border-color: var(--gold) !important;
        color: #fff !important;
      }
      .stButton > button[kind="primary"]:hover {
        background: var(--gold-soft) !important;
        border-color: var(--gold-soft) !important;
        transform: translateY(-1px);
        box-shadow: 0 6px 16px rgba(232, 126, 40, 0.28);
      }

      /* ===== Strategy segmented control ===== */
      [data-testid="stSegmentedControl"] button {
        font-size: .95rem !important;
        padding: .55rem 1.1rem !important;
        border-radius: 12px !important;
        letter-spacing: 0.02em;
      }
      [data-testid="stSegmentedControl"] button[aria-pressed="true"],
      [data-testid="stSegmentedControl"] button[data-selected="true"] {
        background: var(--gold) !important;
        color: #fff !important;
        border-color: var(--gold) !important;
      }

      /* ===== Cards (mayimiao .card 同款) ===== */
      [data-testid="stVerticalBlockBorderWrapper"] {
        background: var(--bg-card) !important;
        border: 1px solid var(--border) !important;
        border-radius: var(--radius-lg) !important;
        margin-bottom: 1rem !important;
        position: relative;
        transition: all .25s cubic-bezier(.4,0,.2,1);
      }
      /* 顶部金色装饰条（hover 时显示） */
      [data-testid="stVerticalBlockBorderWrapper"]::before {
        content: ''; position: absolute; top: 0; left: 0; right: 0; height: 2px;
        border-radius: var(--radius-lg) var(--radius-lg) 0 0;
        background: linear-gradient(to right, transparent, var(--gold), transparent);
        opacity: 0; transition: opacity .25s; pointer-events: none;
      }
      [data-testid="stVerticalBlockBorderWrapper"]:hover {
        border-color: var(--border-gold) !important;
        transform: translateY(-2px);
        box-shadow: 0 12px 32px rgba(0, 0, 0, 0.06);
      }
      [data-testid="stVerticalBlockBorderWrapper"]:hover::before { opacity: 1; }

      /* Card inner padding */
      [data-testid="stVerticalBlockBorderWrapper"] > div {
        padding: 1.4rem 1.6rem !important;
      }

      /* ===== Metric (4 big numbers) — 加底框，金橙数字 ===== */
      [data-testid="stMetric"] {
        background: var(--bg-elevated);
        padding: 14px 16px;
        border-radius: 12px;
        border: 1px solid transparent;
        transition: border-color .2s, background .2s;
      }
      [data-testid="stMetric"]:hover {
        border-color: var(--border-gold);
        background: #F7F2EA;
      }
      [data-testid="stMetricValue"] {
        font-size: 1.85rem !important;
        font-weight: 500 !important;
        color: var(--gold-soft) !important;
        letter-spacing: -0.005em !important;
        line-height: 1.2 !important;
      }
      [data-testid="stMetricLabel"],
      [data-testid="stMetricLabel"] p {
        font-size: 11px !important;
        font-weight: 500 !important;
        color: var(--gold) !important;
        opacity: 1 !important;
        letter-spacing: 0.04em !important;
      }

      /* ===== Sidebar ===== */
      section[data-testid="stSidebar"] {
        background: var(--bg-elevated) !important;
        border-right: 1px solid var(--border) !important;
      }
      section[data-testid="stSidebar"] h2 {
        font-size: .98rem !important;
        color: var(--text-soft) !important;
        margin-top: .6rem !important;
        font-weight: 500 !important;
        letter-spacing: 0.02em;
      }
      section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
        font-size: .78rem;
      }

      /* ===== Pool tabs (全市场/自选/合并) ===== */
      button[data-baseweb="tab"] {
        font-size: 1rem !important;
        font-weight: 400 !important;
        color: var(--text-dim) !important;
      }
      button[data-baseweb="tab"][aria-selected="true"] {
        color: var(--gold-soft) !important;
        font-weight: 500 !important;
      }
      div[data-baseweb="tab-highlight"] { background: var(--gold) !important; }

      /* ===== Inputs ===== */
      input, textarea, select {
        border-radius: 10px !important;
        border-color: var(--border) !important;
      }
      input:focus, textarea:focus {
        border-color: var(--gold) !important;
        box-shadow: 0 0 0 3px var(--gold-glow) !important;
      }

      /* ===== Slider ===== */
      [data-testid="stSlider"] [role="slider"] { background: var(--gold) !important; }

      /* ===== Expander ===== */
      [data-testid="stExpander"] {
        border-radius: 10px !important;
        border: 1px solid var(--border) !important;
        background: var(--bg-card-hover) !important;
      }
      [data-testid="stExpander"] summary {
        font-size: .8rem !important;
        color: var(--text-dim) !important;
        padding: .4rem .8rem !important;
      }
      [data-testid="stExpander"] summary p {
        font-size: .8rem !important;
        color: var(--text-dim) !important;
        font-weight: 400 !important;
      }
      /* Expander body — 收紧 */
      [data-testid="stExpander"] [data-testid="stExpanderDetails"] {
        padding: .4rem .8rem .8rem !important;
      }

      /* ===== Custom: 更多详情 grid (替代 st.write 粗体) ===== */
      .card-details-grid {
        display: grid;
        grid-template-columns: repeat(2, 1fr);
        column-gap: 28px;
        row-gap: 6px;
        font-size: .8rem;
        font-variant-numeric: tabular-nums;
      }
      .detail-row {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        padding: 2px 0;
      }
      .detail-label {
        color: var(--text-dim);
        font-size: .76rem;
        font-weight: 400;
        letter-spacing: 0.02em;
      }
      .detail-value {
        color: var(--text-soft);
        font-weight: 400;
      }
      @media (max-width: 600px) {
        .card-details-grid { grid-template-columns: 1fr; }
      }

      /* Tabular numbers globally (数字等宽，对齐美观) */
      [data-testid="stMetricValue"],
      .ticker-spot, .sec-value, .detail-value {
        font-variant-numeric: tabular-nums;
      }
      /* Sidebar 顶部留点空（顶上不要紧贴折叠按钮） */
      section[data-testid="stSidebar"] > div:first-child { padding-top: .5rem; }

      /* ===== Progress / Misc ===== */
      .stProgress > div > div { background: var(--gold) !important; }
      hr { border-color: var(--border) !important; }

      /* ===== Custom: Card head (ticker / dte / refresh) ===== */
      .card-head {
        display: flex; align-items: center; gap: 14px;
        margin-bottom: 8px; flex-wrap: wrap;
      }
      .ticker-block {
        display: flex; align-items: baseline; gap: 10px;
        flex: 1 1 220px;
      }
      .ticker-name {
        font-size: 1.4rem; font-weight: 600; color: var(--text);
        letter-spacing: -0.005em;
      }
      .ticker-spot {
        font-size: 1.15rem; font-weight: 500; color: var(--gold-soft);
        font-variant-numeric: tabular-nums;
      }
      .ticker-spot-label {
        font-size: 11px; color: var(--text-faint);
        letter-spacing: 0.04em;
      }
      .dte-block {
        display: flex; align-items: center; gap: 10px;
      }
      .dte-chip {
        display: inline-block; padding: 4px 12px; border-radius: 999px;
        background: var(--gold-glow); color: var(--gold-soft);
        font-size: 11px; font-weight: 500; letter-spacing: 0.04em;
      }
      .dte-detail {
        font-size: 12px; color: var(--text-dim);
        display: inline-flex; align-items: center; gap: 4px;
      }

      .strategy-line {
        font-size: 14px; color: var(--text-soft);
        margin-bottom: 14px; line-height: 1.6;
      }
      .strategy-line b { color: var(--text); font-weight: 500; }

      /* ===== Custom: Discount pill ===== */
      .discount-pill {
        display: inline-block; padding: 3px 10px; border-radius: 999px;
        font-size: 12px; font-weight: 500; letter-spacing: 0.04em;
        margin-left: 6px;
      }
      .discount-pill.good { background: var(--good-glow); color: var(--good); }
      .discount-pill.bad  { background: var(--warn-glow); color: var(--gold-soft); }

      /* ===== Custom: Secondary 3-col grid ===== */
      .sec-row {
        display: grid; grid-template-columns: repeat(3, 1fr);
        gap: 16px; margin: 12px 0 8px;
        padding: 14px; background: var(--bg-elevated);
        border-radius: 12px;
      }
      .sec-cell {
        display: flex; flex-direction: column; gap: 4px;
      }
      .sec-label {
        font-size: 11px; color: var(--gold);
        letter-spacing: 0.04em; font-weight: 500;
      }
      .sec-value {
        font-size: 1rem; color: var(--text); font-weight: 500;
      }
      .sec-hint {
        font-size: 12px; color: var(--text-dim);
      }
      @media (max-width: 700px) {
        .sec-row { grid-template-columns: 1fr; }
      }

      /* ===== Custom: Page-top freshness bar ===== */
      .freshness-bar {
        display: inline-flex; align-items: center; gap: 8px;
        padding: 6px 12px; border-radius: 8px;
        background: var(--bg-elevated);
        font-size: 13px; color: var(--text-dim);
        margin-bottom: 8px;
      }
      .freshness-bar.warn {
        background: var(--warn-glow); color: var(--gold-soft);
      }
      .freshness-bar.ok-ago { color: var(--good); }
    </style>
    """
)


# ============================================================
#               STRATEGY DISPLAY CONFIG
# ============================================================
STRATEGIES_DISPLAY = {
    "csp": {
        "tab_label": "现金担保卖看跌",
        "subtitle": "Cash-Secured Put · 把卖期权当成卖保险（折扣买入）",
        "metric1_label": "接货价",
        "metric1_help": "股价跌到此价您按这个价格接 100 股；接货价 = 出险价",
        "metric2_label": "出险概率",
        "metric2_help": "到期日跌破接货价的概率（用 |Delta| 近似）",
        "metric4_label": "占用资金",
        "metric4_help": "接货价 × 100，您要在账户冻结的现金",
        "strategy_line_template": "承诺以 <b>${strike:.2f}</b> 接 100 股 {ticker}",
    },
    "covered_call": {
        "tab_label": "备兑卖看涨",
        "subtitle": "Covered Call · 持股期间收保险费，被叫走则按行权价卖出",
        "metric1_label": "被叫走价",
        "metric1_help": "股价高于此价时您的持仓会以此价被卖出（叫走）",
        "metric2_label": "被叫走概率",
        "metric2_help": "到期日股价高于行权价的概率（用 |Delta| 近似）",
        "metric4_label": "持仓市值",
        "metric4_help": "现价 × 100，作为底仓的市值参考",
        "strategy_line_template": "持有 100 股 {ticker}，承诺 <b>${strike:.2f}</b> 卖出",
    },
    "bull_put_spread": {
        "tab_label": "牛市看跌价差",
        "subtitle": "Bull Put Spread · 卖高 PUT + 买低 PUT，最大亏损有限",
        "metric1_label": "短腿接货价",
        "metric1_help": "卖出的 PUT 行权价（短腿）",
        "metric2_label": "出险概率",
        "metric2_help": "短腿被行权概率（用短腿 |Delta| 近似）",
        "metric4_label": "最大风险",
        "metric4_help": "(价差宽度 − 净保费) × 100，亏损上限",
        "strategy_line_template": "卖 <b>${strike:.2f}</b> PUT + 买更低行权价 PUT 对冲",
    },
    "bear_call_spread": {
        "tab_label": "熊市看涨价差",
        "subtitle": "Bear Call Spread · 卖低 CALL + 买高 CALL，最大亏损有限",
        "metric1_label": "短腿被叫走价",
        "metric1_help": "卖出的 CALL 行权价（短腿）",
        "metric2_label": "被叫走概率",
        "metric2_help": "短腿被行权概率（用短腿 |Delta| 近似）",
        "metric4_label": "最大风险",
        "metric4_help": "(价差宽度 − 净保费) × 100，亏损上限",
        "strategy_line_template": "卖 <b>${strike:.2f}</b> CALL + 买更高行权价 CALL 对冲",
    },
}


# ============================================================
#                       SESSION STATE
# ============================================================
if "selected_buckets" not in st.session_state:
    st.session_state.selected_buckets = list(DTE_BUCKETS)
if "visible_tickers" not in st.session_state:
    st.session_state.visible_tickers = []
if "selected_strategy" not in st.session_state:
    st.session_state.selected_strategy = "csp"


# ============================================================
#                         HEADER
# ============================================================
header_l, header_r1, header_r2 = st.columns([5, 1.3, 1.3])
with header_l:
    st.title("卖期权机会扫描器")
    st.caption("Cash-Secured Put · Covered Call · Credit Spread")
with header_r1:
    btn_refresh_current = st.button(
        "刷新当前",
        type="primary",
        use_container_width=True,
        help="只重扫当前可见卡片的 ticker × 选中 chip 档（更快）",
    )
with header_r2:
    btn_refresh_all = st.button(
        "全量重扫",
        use_container_width=True,
        help="扫所有 8 档 DTE × 全部股票（当前策略），耗时 15-20 分钟",
    )

# 数据源行 — 纯文字，去掉 :material/bolt:
src_label = "老虎 OpenAPI · 实时" if DATA_SOURCE == "tiger" else "yfinance（备胎）"
src_warn = ""
if DATA_SOURCE == "tiger" and not tiger_configured():
    src_warn = " · ⚠️ 老虎 API 未配置完整"
st.caption(f"数据源：{src_label}{src_warn}")


# ============================================================
#               STRATEGY SELECTOR (single segmented)
# ============================================================
strategy_keys = list(STRATEGIES_DISPLAY.keys())
selected_strategy = st.segmented_control(
    "策略",
    options=strategy_keys,
    format_func=lambda k: STRATEGIES_DISPLAY[k]["tab_label"],
    selection_mode="single",
    default=st.session_state.selected_strategy,
    label_visibility="collapsed",
    key="strategy_seg",
)
if selected_strategy is None:
    selected_strategy = st.session_state.selected_strategy
st.session_state.selected_strategy = selected_strategy
strategy_cfg = STRATEGIES_DISPLAY[selected_strategy]
st.caption(f"**{strategy_cfg['tab_label']}** — {strategy_cfg['subtitle']}")


# ============================================================
#                      LOAD LATEST DATA
# ============================================================
df, generated_at = load_latest(strategy=selected_strategy)
if df.empty:
    st.info(
        f"策略「{strategy_cfg['tab_label']}」还没有数据快照。"
        f"在终端跑 `python scraper.py --strategy {selected_strategy}` "
        f"或点右上角「全量重扫」。"
    )
    st.stop()

# Freshness — 用 st.html 自定义样式 + 纯文字
if generated_at:
    try:
        ts = datetime.fromisoformat(generated_at)
        delta_min = (datetime.now() - ts).total_seconds() / 60.0
        ts_str = ts.strftime("%Y-%m-%d %H:%M:%S")
        if delta_min < 1:
            since = "刚刚"
        elif delta_min < 60:
            since = f"{int(delta_min)} 分钟前"
        elif delta_min < 1440:
            since = f"{int(delta_min/60)} 小时前"
        else:
            since = f"{int(delta_min/1440)} 天前"
        warn = delta_min > 30
        cls = "freshness-bar warn" if warn else "freshness-bar"
        suffix = "（建议点「刷新当前」）" if warn else ""
        st.html(
            f'<div class="{cls}">📅 数据更新于 <b>{h(ts_str)}</b> · {h(since)}{h(suffix)}</div>'
        )
    except Exception:
        st.caption(f"数据更新于 {generated_at}")

st.warning(
    "**免责声明**：本工具仅供数据展示和研究参考，**不构成任何投资建议**。"
    "期权交易存在重大亏损风险，决策前请咨询持牌投资顾问。"
)


# ============================================================
#                      REFRESH ACTIONS
# ============================================================
def _do_scrape(tickers, buckets, label: str, incremental: bool):
    from scraper import build_universe, run as scraper_run

    universe = tickers if tickers else build_universe()
    progress = st.progress(0.0, text=f"准备 {label}...")

    def cb(ticker, idx, total):
        pct = min(idx / max(total, 1), 1.0)
        progress.progress(pct, text=f"{label}：拉取 {ticker} ({idx}/{total})")

    rc = scraper_run(
        tickers=universe,
        dte_buckets=buckets,
        strategy=selected_strategy,
        progress_cb=cb,
        incremental=incremental,
    )
    progress.progress(1.0, text="完成")
    return rc


if btn_refresh_current:
    buckets = st.session_state.selected_buckets or list(DTE_BUCKETS)
    visible = list(dict.fromkeys(st.session_state.get("visible_tickers", [])))
    if not visible:
        visible = None
    label_str = "、".join(DTE_LABELS.get(b, str(b)) for b in buckets)
    n_str = f"{len(visible)} 只" if visible else "全部"
    with st.spinner(f"正在拉取「{label_str}」档 × {n_str} 股票（{strategy_cfg['tab_label']}）..."):
        rc = _do_scrape(visible, buckets, "刷新当前", incremental=bool(visible))
    if rc == 0:
        st.success(f"已更新「{label_str}」档")
        st.rerun()
    else:
        st.error("拉取失败，看终端日志")

if btn_refresh_all:
    with st.spinner(f"正在扫所有 8 档 × 全部股票（{strategy_cfg['tab_label']}），预计 15-20 分钟..."):
        rc = _do_scrape(None, list(DTE_BUCKETS), "全量重扫", incremental=False)
    if rc == 0:
        st.success("已更新全部 8 档")
        st.rerun()
    else:
        st.error("拉取失败，看终端日志")


# ============================================================
#                         SIDEBAR
# ============================================================
with st.sidebar:
    st.header("筛选", divider="gray")
    max_delta = st.slider(
        "出险概率上限",
        min_value=0.0, max_value=0.7, value=DEFAULT_MAX_DELTA, step=0.05,
        help='先按此过滤，再按年化排序（即"安全垫内最高收益"）',
    )
    min_annualized = st.slider(
        "最低年化收益",
        min_value=0.0, max_value=0.5, value=DEFAULT_MIN_ANNUALIZED, step=0.01,
    )
    min_oi = st.slider(
        "最低持仓量 OI",
        min_value=0, max_value=2000, value=DEFAULT_MIN_OI, step=50,
    )
    sort_choice = st.selectbox(
        "排序方式",
        [
            "安全垫内最高年化（推荐）",
            "纯年化高→低",
            "出险概率低→高",
            "性价比（年化 ÷ 出险）",
        ],
    )

    st.header("自选股", divider="gray")
    sym_count = len(load_symbols())
    age = cache_age_days()
    cap = f"股票库 {sym_count:,} 只 · 已过滤 ETF"
    if age is not None:
        cap += f" · 缓存 {age:.0f} 天"
    st.caption(cap)
    if st.button("刷新股票库", use_container_width=True):
        with st.spinner("拉取美股代码..."):
            n = refresh_symbols()
        st.success(f"已更新 {n:,} 只")
        st.rerun()

    def _searchbox_cb(query: str):
        if not query or len(query) < 1:
            return []
        out = []
        for m in search_symbols(query, limit=10, exclude_etf=True):
            label = f"{m['ticker']} · {(m.get('name') or '')[:35]}"
            out.append((label, m["ticker"]))
        return out

    selected_ticker = st_searchbox(
        search_function=_searchbox_cb,
        placeholder="代码或公司名（边输边搜）",
        key="symbol_searchbox",
        rerun_on_update=True,
        clear_on_submit=True,
    )
    if selected_ticker:
        add_to_watchlist(selected_ticker)
        st.toast(f"已加入 {selected_ticker}")
        st.rerun()

    wl = load_watchlist()
    if wl:
        st.caption(f"我的自选 · {len(wl)} 只")
        for t in wl:
            c1, c2 = st.columns([4, 1])
            c1.markdown(f"**{t}**")
            if c2.button("×", key=f"del_{t}", help=f"移除 {t}"):
                remove_from_watchlist(t)
                st.rerun()
    else:
        st.caption("（自选股为空）")


# ============================================================
#                    DTE CHIPS
# ============================================================
chip_format = lambda b: DTE_LABELS.get(b, f"{b}天")
selected_buckets = st.segmented_control(
    "产品周期",
    options=list(DTE_BUCKETS),
    format_func=chip_format,
    selection_mode="multi",
    default=list(DTE_BUCKETS),
    key=f"dte_chip_{selected_strategy}",
)
st.session_state.selected_buckets = (
    list(selected_buckets) if selected_buckets else list(DTE_BUCKETS)
)


# ============================================================
#                    FILTER + SORT
# ============================================================
def apply_global_filters(d: pd.DataFrame) -> pd.DataFrame:
    d = d[
        (d["bid"] >= MIN_BID)
        & (d["mid"] >= MIN_MID)
        & (d["iv"] <= MAX_IV)
        & (d["delta"].abs() > 0.001)
    ]
    if selected_buckets and "bucket" in d.columns:
        d = d[d["bucket"].isin(selected_buckets)]
    d = d[d["prob_assign"] <= max_delta]
    d = d[d["annualized"] >= min_annualized]
    d = d[d["oi"] >= min_oi]
    return d


def apply_sort(d: pd.DataFrame) -> pd.DataFrame:
    if sort_choice.startswith("安全垫"):
        return d.sort_values("annualized", ascending=False)
    if sort_choice.startswith("纯年化"):
        return d.sort_values("annualized", ascending=False)
    if sort_choice.startswith("出险"):
        return d.sort_values("prob_assign", ascending=True)
    d2 = d.assign(_score=d["annualized"] / d["prob_assign"].replace(0, 0.01))
    return d2.sort_values("_score", ascending=False).drop(columns=["_score"])


# ============================================================
#                          CARD RENDERER
# ============================================================
def render_card(row, tab_id: str):
    st.session_state.visible_tickers.append(row["ticker"])
    cfg = STRATEGIES_DISPLAY[selected_strategy]
    is_spread = selected_strategy in ("bull_put_spread", "bear_call_spread")
    is_cc = selected_strategy == "covered_call"
    bucket_label = DTE_LABELS.get(int(row.get("bucket", 0)), f"{int(row['dte'])}天")

    with st.container(border=True):
        # ---- Card head: ticker · spot | dte chip | refresh button ----
        head_l, head_r = st.columns([6, 1])
        with head_l:
            st.html(
                f'''
                <div class="card-head">
                  <div class="ticker-block">
                    <span class="ticker-name">{h(row["ticker"])}</span>
                    <span class="ticker-spot">${row["spot"]:.2f}</span>
                    <span class="ticker-spot-label">现价</span>
                  </div>
                  <div class="dte-block">
                    <span class="dte-chip">{h(bucket_label)}</span>
                    <span class="dte-detail">{SVG_CLOCK}{int(row["dte"])} 天 · {h(row["expiry"])}</span>
                  </div>
                </div>
                '''
            )
        with head_r:
            single_key = f"refresh_{row['ticker']}_{int(row.get('bucket', 0))}_{tab_id}_{row.name}"
            if st.button(
                "↻",
                key=single_key,
                help=f"重拉 {row['ticker']} {bucket_label}",
                use_container_width=True,
            ):
                from scraper import refresh_single
                with st.spinner(f"重拉 {row['ticker']} ..."):
                    rc = refresh_single(
                        row["ticker"],
                        dte_buckets=[int(row.get("bucket", 0))],
                        strategy=selected_strategy,
                    )
                if rc == 0:
                    st.toast(f"已更新 {row['ticker']}")
                    st.rerun()
                else:
                    st.toast("更新失败")

        # ---- Strategy line ----
        st.html(
            f'<div class="strategy-line">'
            f'{cfg["strategy_line_template"].format(strike=row["strike"], ticker=h(row["ticker"]))}'
            f'</div>'
        )
        if is_spread:
            st.html(
                f'<div class="strategy-line" style="margin-top:-10px;font-size:12px;">'
                f'短腿 ${row["strike"]:.2f} · 长腿 ${row["long_strike"]:.2f} · '
                f'价差宽度 ${row["spread_width"]:.2f}</div>'
            )

        # ---- 4 BIG metrics ----
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric(cfg["metric1_label"], f"${row['strike']:.2f}", help=cfg["metric1_help"])
        with m2:
            st.metric(cfg["metric2_label"], f"{row['prob_assign']*100:.1f}%", help=cfg["metric2_help"])
        with m3:
            st.metric(
                "年化收益",
                f"{row['annualized']*100:.1f}%",
                help="(净保费 ÷ 占用资金) × (365 ÷ 剩余天数)",
            )
        with m4:
            cash = row.get("cash_required") or row["strike"] * 100
            st.metric(cfg["metric4_label"], f"${float(cash):,.0f}", help=cfg["metric4_help"])

        # ---- Secondary 3-col ----
        cost_basis = float(row.get("cost_basis") or (row["strike"] - row["mid"]))
        cb_pct = float(row.get("cost_basis_vs_spot") or 0)
        cb_class = "good" if cb_pct <= 0 else "bad"
        cb_pct_str = f"{cb_pct*100:+.1f}%"
        premium = row["mid"]

        if is_cc:
            cap_pct = float(row.get("upside_cap_pct") or 0)
            cap_color_class = "good" if cap_pct >= 0 else "bad"
            sec_html = f'''
              <div class="sec-row">
                <div class="sec-cell">
                  <span class="sec-label">{"净保费" if is_spread else "保险费"}</span>
                  <span class="sec-value">${premium:.2f}/股</span>
                  <span class="sec-hint">立刻入账 ${premium*100:,.0f}</span>
                </div>
                <div class="sec-cell">
                  <span class="sec-label">上行被截断</span>
                  <span class="sec-value">${float(row.get("upside_cap", 0)):.2f}/股</span>
                  <span class="sec-hint">
                    <span class="discount-pill {cap_color_class}">较现价 {cap_pct*100:+.1f}%</span>
                    被叫走时机会成本
                  </span>
                </div>
                <div class="sec-cell">
                  <span class="sec-label">流动性</span>
                  <span class="sec-value">OI {int(row["oi"]):,}</span>
                  <span class="sec-hint">价差 ${row["spread"]:.2f} · 成交 {int(row["volume"]):,}</span>
                </div>
              </div>
            '''
        elif is_spread:
            sec_html = f'''
              <div class="sec-row">
                <div class="sec-cell">
                  <span class="sec-label">净保费</span>
                  <span class="sec-value">${premium:.2f}/股</span>
                  <span class="sec-hint">立刻入账 ${premium*100:,.0f}</span>
                </div>
                <div class="sec-cell">
                  <span class="sec-label">最大盈利</span>
                  <span class="sec-value">${float(row.get("max_profit", 0)):,.0f}</span>
                  <span class="sec-hint">价差宽度 ${row["spread_width"]:.2f}</span>
                </div>
                <div class="sec-cell">
                  <span class="sec-label">流动性</span>
                  <span class="sec-value">OI {int(row["oi"]):,}</span>
                  <span class="sec-hint">价差 ${row["spread"]:.2f} · 成交 {int(row["volume"]):,}</span>
                </div>
              </div>
            '''
        else:  # CSP
            sec_html = f'''
              <div class="sec-row">
                <div class="sec-cell">
                  <span class="sec-label">保险费</span>
                  <span class="sec-value">${premium:.2f}/股</span>
                  <span class="sec-hint">立刻入账 ${premium*100:,.0f}</span>
                </div>
                <div class="sec-cell">
                  <span class="sec-label">接货成本</span>
                  <span class="sec-value">${cost_basis:.2f}/股</span>
                  <span class="sec-hint">
                    <span class="discount-pill {cb_class}">较现价 {cb_pct_str}</span>
                    出险后实际持仓价
                  </span>
                </div>
                <div class="sec-cell">
                  <span class="sec-label">流动性</span>
                  <span class="sec-value">OI {int(row["oi"]):,}</span>
                  <span class="sec-hint">价差 ${row["spread"]:.2f} · 成交 {int(row["volume"]):,}</span>
                </div>
              </div>
            '''
        st.html(sec_html)

        # ---- Details ----
        with st.expander("更多详情 · IV / Delta / Bid-Ask"):
            detail_pairs = [
                ("隐含波动率 IV", f"{row['iv']*100:.1f}%"),
                ("Delta", f"{row['delta']:.3f}"),
                ("Bid / Ask", f"${row['bid']:.2f} / ${row['ask']:.2f}"),
                ("Bid-Ask 价差", f"${row['spread']:.2f}"),
                ("成交量", f"{int(row['volume']):,}"),
                ("保险费 mid", f"${row['mid']:.2f}"),
            ]
            if is_spread:
                detail_pairs += [
                    ("最大风险", f"${float(row.get('max_risk', 0)):,.0f}"),
                    ("最大盈利", f"${float(row.get('max_profit', 0)):,.0f}"),
                ]
            rows_html = "".join(
                f'<div class="detail-row">'
                f'<span class="detail-label">{h(label)}</span>'
                f'<span class="detail-value">{h(value)}</span>'
                f'</div>'
                for label, value in detail_pairs
            )
            st.html(f'<div class="card-details-grid">{rows_html}</div>')


def render_results(d: pd.DataFrame, tab_id: str, empty_hint: str):
    d = apply_global_filters(d)
    d = apply_sort(d)
    if d.empty:
        st.info(empty_hint)
        return
    st.subheader(f"命中机会 · {len(d):,} 条", divider="gray")
    TOP_N = 50
    if len(d) > TOP_N:
        st.caption(f"仅展示前 {TOP_N} 条 · 共 {len(d):,} 条")
    for _, row in d.head(TOP_N).iterrows():
        render_card(row, tab_id)


st.session_state.visible_tickers = []

# ============================================================
#                       POOL TABS
# ============================================================
qqq = set(get_qqq100())
my_wl = set(load_watchlist())

tab_market, tab_watch, tab_merge = st.tabs(
    ["全市场", f"我的自选（{len(my_wl)}）", "合并 ★"]
)

with tab_market:
    df_m = df[df["ticker"].isin(qqq)]
    render_results(df_m, "mkt", "全市场暂无满足条件的机会，可放宽筛选或换 chip。")

with tab_watch:
    if not my_wl:
        st.info("还没有自选股。在左侧栏搜索加入。")
    else:
        df_w = df[df["ticker"].isin(my_wl)]
        render_results(df_w, "wch", "您的自选股暂无满足条件的机会。")

with tab_merge:
    pool = qqq | my_wl
    df_x = df[df["ticker"].isin(pool)] if pool else df
    render_results(df_x, "all", "暂无满足条件的机会。")


# ============================================================
#                          FOOTER
# ============================================================
st.divider()
st.caption(
    "**指标说明**：「年化收益」=（净保费 ÷ 占用资金）×（365 ÷ 剩余天数）；"
    "「出险概率」≈ |Delta|（风险中性概率，仅近似参考）。"
)
st.caption("数据来源：老虎 OpenAPI（实时）。本工具不构成投资建议，下单请以券商实时报价为准。")
