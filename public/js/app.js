/* ============================================================
   主交互逻辑
   ============================================================ */

const App = (() => {

  // ---------- Strategy display config ----------
  const STRATEGIES = {
    csp: {
      label: '现金担保卖看跌',
      subtitle: 'Cash-Secured Put · 把卖期权当成卖保险（折扣买入）',
      metric1: { label: '接货价', help: '股价跌到此价您按这个价格接 100 股；接货价 = 出险价' },
      metric2: { label: '出险概率', help: '到期日跌破接货价的概率（用 |Delta| 近似）' },
      metric4: { label: '占用资金', help: '接货价 × 100，您要在账户冻结的现金' },
      strategyLine: (r) => `承诺以 <b>$${r.strike.toFixed(2)}</b> 接 100 股 ${r.ticker}`,
      kind: 'csp',
    },
    covered_call: {
      label: '备兑卖看涨',
      subtitle: 'Covered Call · 持股期间收保险费，被叫走则按行权价卖出',
      metric1: { label: '被叫走价', help: '股价高于此价时您的持仓会以此价被卖出（叫走）' },
      metric2: { label: '被叫走概率', help: '到期日股价高于行权价的概率（用 |Delta| 近似）' },
      metric4: { label: '持仓市值', help: '现价 × 100，作为底仓的市值参考' },
      strategyLine: (r) => `持有 100 股 ${r.ticker}，承诺 <b>$${r.strike.toFixed(2)}</b> 卖出`,
      kind: 'covered_call',
    },
    bull_put_spread: {
      label: '牛市看跌价差',
      subtitle: 'Bull Put Spread · 卖高 PUT + 买低 PUT，最大亏损有限',
      metric1: { label: '短腿接货价', help: '卖出的 PUT 行权价（短腿）' },
      metric2: { label: '出险概率', help: '短腿被行权概率（用短腿 |Delta| 近似）' },
      metric4: { label: '最大风险', help: '(价差宽度 − 净保费) × 100，亏损上限' },
      strategyLine: (r) => `卖 <b>$${r.strike.toFixed(2)}</b> PUT + 买更低行权价 PUT 对冲`,
      kind: 'spread',
    },
    bear_call_spread: {
      label: '熊市看涨价差',
      subtitle: 'Bear Call Spread · 卖低 CALL + 买高 CALL，最大亏损有限',
      metric1: { label: '短腿被叫走价', help: '卖出的 CALL 行权价（短腿）' },
      metric2: { label: '被叫走概率', help: '短腿被行权概率（用短腿 |Delta| 近似）' },
      metric4: { label: '最大风险', help: '(价差宽度 − 净保费) × 100，亏损上限' },
      strategyLine: (r) => `卖 <b>$${r.strike.toFixed(2)}</b> CALL + 买更高行权价 CALL 对冲`,
      kind: 'spread',
    },
  };

  const DTE_LABELS = { 7: '1周', 14: '2周', 30: '1月', 45: '45天', 60: '2月', 90: '3月', 180: '半年', 365: '1年' };

  // ---------- State ----------
  const state = {
    strategy: 'csp',
    pool: 'merged',
    selectedDTE: new Set([7, 14, 30, 45, 60, 90, 180, 365]),
    maxDelta: 0.30,
    minAnnualized: 0.05,
    minOI: 100,
    sortBy: 'safe_yield',
    rows: [],
    snapshotMeta: { generated_at: null },
    qqq100: new Set(),
    watchlist: new Set(),
    role: null,    // 'admin' / 'guest' / null
  };

  // ---------- Watchlist (admin: server, guest: localStorage) ----------
  function loadWatchlistLocal() {
    try {
      const v = JSON.parse(localStorage.getItem('watchlist') || '[]');
      return new Set(Array.isArray(v) ? v : []);
    } catch { return new Set(); }
  }
  function saveWatchlistLocal() {
    localStorage.setItem('watchlist', JSON.stringify([...state.watchlist]));
  }

  async function watchlistAdd(ticker) {
    if (state.role === 'admin') {
      const arr = await API.addToWatchlist(ticker);
      state.watchlist = new Set(arr);
    } else {
      state.watchlist.add(ticker);
      saveWatchlistLocal();
    }
  }

  async function watchlistRemove(ticker) {
    if (state.role === 'admin') {
      const arr = await API.removeFromWatchlist(ticker);
      state.watchlist = new Set(arr);
    } else {
      state.watchlist.delete(ticker);
      saveWatchlistLocal();
    }
  }

  async function watchlistInit() {
    if (state.role === 'admin') {
      try {
        state.watchlist = new Set(await API.getWatchlist());
      } catch (e) {
        console.warn('admin watchlist fetch failed, fallback to local:', e);
        state.watchlist = loadWatchlistLocal();
      }
    } else {
      state.watchlist = loadWatchlistLocal();
    }
  }

  // ---------- Helpers ----------
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
    }[c]));
  }
  function fmtMoney(v) {
    return '$' + Number(v).toLocaleString('en-US', { maximumFractionDigits: 0 });
  }
  function fmtMoneyPrec(v, p = 2) {
    return '$' + Number(v).toFixed(p);
  }
  function fmtPct(v, p = 1) { return (v * 100).toFixed(p) + '%'; }
  function fmtSignedPct(v, p = 1) {
    const sign = v >= 0 ? '+' : '';
    return sign + (v * 100).toFixed(p) + '%';
  }
  function ago(iso) {
    if (!iso) return '';
    const ts = new Date(iso);
    const minutes = (Date.now() - ts.getTime()) / 60000;
    if (minutes < 1) return '刚刚';
    if (minutes < 60) return `${Math.floor(minutes)} 分钟前`;
    if (minutes < 1440) return `${Math.floor(minutes / 60)} 小时前`;
    return `${Math.floor(minutes / 1440)} 天前`;
  }

  // ---------- Filtering & sorting ----------
  function applyFilters(rows) {
    return rows.filter(r => {
      if (state.selectedDTE.size && !state.selectedDTE.has(r.bucket)) return false;
      if (r.prob_assign > state.maxDelta) return false;
      if (r.annualized < state.minAnnualized) return false;
      if ((r.oi || 0) < state.minOI) return false;
      // Pool filter
      if (state.pool === 'market' && !state.qqq100.has(r.ticker)) return false;
      if (state.pool === 'watchlist' && !state.watchlist.has(r.ticker)) return false;
      // 'merged' = no pool filter
      return true;
    });
  }
  function applySort(rows) {
    const sorted = [...rows];
    if (state.sortBy === 'prob_assign') {
      sorted.sort((a, b) => a.prob_assign - b.prob_assign);
    } else if (state.sortBy === 'ratio') {
      sorted.sort((a, b) => (b.annualized / Math.max(b.prob_assign, 0.01)) - (a.annualized / Math.max(a.prob_assign, 0.01)));
    } else {
      sorted.sort((a, b) => b.annualized - a.annualized);
    }
    return sorted;
  }

  // ---------- Render ----------
  function renderCard(r, cfg) {
    const bucketLabel = DTE_LABELS[r.bucket] || `${r.dte}天`;
    const isSpread = cfg.kind === 'spread';
    const isCC = cfg.kind === 'covered_call';

    const cb = r.cost_basis ?? (r.strike - r.mid);
    const cbPct = r.cost_basis_vs_spot ?? ((cb - r.spot) / r.spot);
    const cbClass = cbPct <= 0 ? 'good' : 'bad';
    const cash = r.cash_required ?? r.strike * 100;

    let secCells = '';
    if (isCC) {
      const capPct = r.upside_cap_pct ?? 0;
      const capClass = capPct >= 0 ? 'good' : 'bad';
      secCells = `
        <div class="sec-cell">
          <span class="sec-label">保险费</span>
          <span class="sec-value">${fmtMoneyPrec(r.mid)}/股</span>
          <span class="sec-hint">立刻入账 ${fmtMoney(r.mid * 100)}</span>
        </div>
        <div class="sec-cell">
          <span class="sec-label">上行被截断</span>
          <span class="sec-value">${fmtMoneyPrec(r.upside_cap || 0)}/股</span>
          <span class="sec-hint">
            <span class="discount-pill ${capClass}">较现价 ${fmtSignedPct(capPct)}</span>
            被叫走时机会成本
          </span>
        </div>
        <div class="sec-cell">
          <span class="sec-label">流动性</span>
          <span class="sec-value">OI ${(r.oi || 0).toLocaleString()}</span>
          <span class="sec-hint">价差 ${fmtMoneyPrec(r.spread || 0)} · 成交 ${(r.volume || 0).toLocaleString()}</span>
        </div>`;
    } else if (isSpread) {
      secCells = `
        <div class="sec-cell">
          <span class="sec-label">净保费</span>
          <span class="sec-value">${fmtMoneyPrec(r.mid)}/股</span>
          <span class="sec-hint">立刻入账 ${fmtMoney(r.mid * 100)}</span>
        </div>
        <div class="sec-cell">
          <span class="sec-label">最大盈利</span>
          <span class="sec-value">${fmtMoney(r.max_profit || 0)}</span>
          <span class="sec-hint">价差宽度 ${fmtMoneyPrec(r.spread_width || 0)}</span>
        </div>
        <div class="sec-cell">
          <span class="sec-label">流动性</span>
          <span class="sec-value">OI ${(r.oi || 0).toLocaleString()}</span>
          <span class="sec-hint">价差 ${fmtMoneyPrec(r.spread || 0)} · 成交 ${(r.volume || 0).toLocaleString()}</span>
        </div>`;
    } else {  // CSP
      secCells = `
        <div class="sec-cell">
          <span class="sec-label">保险费</span>
          <span class="sec-value">${fmtMoneyPrec(r.mid)}/股</span>
          <span class="sec-hint">立刻入账 ${fmtMoney(r.mid * 100)}</span>
        </div>
        <div class="sec-cell">
          <span class="sec-label">接货成本</span>
          <span class="sec-value">${fmtMoneyPrec(cb)}/股</span>
          <span class="sec-hint">
            <span class="discount-pill ${cbClass}">较现价 ${fmtSignedPct(cbPct)}</span>
            出险后实际持仓价
          </span>
        </div>
        <div class="sec-cell">
          <span class="sec-label">流动性</span>
          <span class="sec-value">OI ${(r.oi || 0).toLocaleString()}</span>
          <span class="sec-hint">价差 ${fmtMoneyPrec(r.spread || 0)} · 成交 ${(r.volume || 0).toLocaleString()}</span>
        </div>`;
    }

    const detailPairs = [
      ['隐含波动率 IV', fmtPct(r.iv)],
      ['Delta', r.delta.toFixed(3)],
      ['Bid / Ask', `${fmtMoneyPrec(r.bid)} / ${fmtMoneyPrec(r.ask)}`],
      ['Bid-Ask 价差', fmtMoneyPrec(r.spread || 0)],
      ['成交量', (r.volume || 0).toLocaleString()],
      ['保险费 mid', fmtMoneyPrec(r.mid)],
    ];
    if (isSpread) {
      detailPairs.push(['最大风险', fmtMoney(r.max_risk || 0)]);
      detailPairs.push(['最大盈利', fmtMoney(r.max_profit || 0)]);
    }
    const detailsHtml = detailPairs.map(([l, v]) =>
      `<div class="detail-row"><span class="detail-label">${escapeHtml(l)}</span><span class="detail-value">${escapeHtml(v)}</span></div>`
    ).join('');

    return `
      <article class="card" data-ticker="${escapeHtml(r.ticker)}">
        <header class="card-head">
          <div class="ticker-block">
            <span class="ticker-name">${escapeHtml(r.ticker)}</span>
            <span class="ticker-spot">${fmtMoneyPrec(r.spot)}</span>
            <span class="ticker-spot-label">现价</span>
          </div>
          <div class="dte-block">
            <span class="dte-chip">${escapeHtml(bucketLabel)}</span>
            <span class="dte-detail">${r.dte} 天 · ${escapeHtml(r.expiry)}</span>
          </div>
          <button class="card-refresh" title="重拉 ${escapeHtml(r.ticker)} ${escapeHtml(bucketLabel)}">↻</button>
        </header>
        <p class="strategy-line">${cfg.strategyLine(r)}</p>
        ${isSpread ? `<p class="strategy-spread-detail">短腿 ${fmtMoneyPrec(r.short_strike || r.strike)} · 长腿 ${fmtMoneyPrec(r.long_strike || 0)} · 价差宽度 ${fmtMoneyPrec(r.spread_width || 0)}</p>` : ''}
        <div class="metrics-grid">
          <div class="metric" title="${escapeHtml(cfg.metric1.help)}">
            <span class="metric-label">${escapeHtml(cfg.metric1.label)}</span>
            <span class="metric-value">${fmtMoneyPrec(r.strike)}</span>
          </div>
          <div class="metric" title="${escapeHtml(cfg.metric2.help)}">
            <span class="metric-label">${escapeHtml(cfg.metric2.label)}</span>
            <span class="metric-value">${fmtPct(r.prob_assign)}</span>
          </div>
          <div class="metric" title="(净保费 ÷ 占用资金) × (365 ÷ 剩余天数)">
            <span class="metric-label">年化收益</span>
            <span class="metric-value">${fmtPct(r.annualized)}</span>
          </div>
          <div class="metric" title="${escapeHtml(cfg.metric4.help)}">
            <span class="metric-label">${escapeHtml(cfg.metric4.label)}</span>
            <span class="metric-value">${fmtMoney(cash)}</span>
          </div>
        </div>
        <div class="sec-row">${secCells}</div>
        <details class="card-details">
          <summary>更多详情 · IV / Delta / Bid-Ask</summary>
          <div class="details-grid">${detailsHtml}</div>
        </details>
      </article>
    `;
  }

  function renderCards() {
    const cfg = STRATEGIES[state.strategy];
    const filtered = applyFilters(state.rows);
    const sorted = applySort(filtered);
    const TOP_N = 50;
    const shown = sorted.slice(0, TOP_N);

    const container = document.getElementById('cardsContainer');
    document.getElementById('resultsCount').textContent = sorted.length.toLocaleString();

    if (sorted.length === 0) {
      container.innerHTML = `<div class="empty">当前筛选下没有匹配的机会，可放宽条件或换 chip。</div>`;
      return;
    }
    let html = shown.map(r => renderCard(r, cfg)).join('');
    if (sorted.length > TOP_N) {
      html = `<p class="caption" style="text-align:center;margin-bottom:8px;">仅展示前 ${TOP_N} 条 · 共 ${sorted.length.toLocaleString()} 条</p>` + html;
    }
    container.innerHTML = html;
  }

  function renderWatchlist() {
    const el = document.getElementById('watchlist');
    document.getElementById('watchCount').textContent = `(${state.watchlist.size})`;
    if (state.watchlist.size === 0) {
      el.innerHTML = `<p class="caption">（自选股为空）</p>`;
      return;
    }
    el.innerHTML = [...state.watchlist].map(t =>
      `<div class="watchlist-item">
        <span class="ticker">${escapeHtml(t)}</span>
        <button class="remove" data-ticker="${escapeHtml(t)}" title="移除">×</button>
      </div>`
    ).join('');
    el.querySelectorAll('.remove').forEach(btn => {
      btn.addEventListener('click', async () => {
        try {
          await watchlistRemove(btn.dataset.ticker);
        } catch (err) {
          showToast('移除失败：' + err.message, 'error');
        }
        renderWatchlist();
        renderCards();
      });
    });
  }

  function updateStrategySubtitle() {
    document.getElementById('strategySubtitle').textContent = STRATEGIES[state.strategy].subtitle;
  }

  function updateFreshness() {
    const el = document.getElementById('freshness');
    if (!state.snapshotMeta.generated_at) { el.textContent = ''; return; }
    const ts = state.snapshotMeta.generated_at;
    const ago_str = ago(ts);
    const minutes = (Date.now() - new Date(ts).getTime()) / 60000;
    el.textContent = `数据更新于 ${ts.replace('T', ' ').slice(0, 19)} · ${ago_str}`;
    el.classList.toggle('warn', minutes > 30);
  }

  // ---------- Loading ----------
  async function loadStrategy(strategy) {
    state.strategy = strategy;
    document.getElementById('cardsContainer').innerHTML = '<p class="loading">加载中…</p>';
    try {
      const data = await API.loadSnapshot(strategy);
      state.rows = data.rows || [];
      state.snapshotMeta = { generated_at: data.generated_at };
      // Build qqq100 set from any source: rows with 'in_qqq' flag, or use all unique tickers as 'market'
      // For prototype, treat everything in the snapshot as 'market'
      state.qqq100 = new Set(state.rows.map(r => r.ticker));
    } catch (err) {
      console.error(err);
      state.rows = [];
      state.snapshotMeta = {};
      document.getElementById('cardsContainer').innerHTML =
        `<div class="empty">数据加载失败：${escapeHtml(err.message)}</div>`;
      return;
    }
    updateStrategySubtitle();
    updateFreshness();
    renderCards();
  }

  // ---------- Event wiring ----------
  function bindEvents() {
    // Strategy selector
    document.querySelectorAll('.strategy-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.strategy-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        loadStrategy(btn.dataset.strategy);
      });
    });

    // Pool tabs
    document.querySelectorAll('.pool-tab').forEach(tab => {
      tab.addEventListener('click', () => {
        document.querySelectorAll('.pool-tab').forEach(t => t.classList.remove('active'));
        tab.classList.add('active');
        state.pool = tab.dataset.pool;
        renderCards();
      });
    });

    // DTE chips
    document.querySelectorAll('#dteChips .chip').forEach(chip => {
      chip.addEventListener('click', () => {
        const dte = parseInt(chip.dataset.dte);
        if (chip.classList.contains('active')) {
          chip.classList.remove('active');
          state.selectedDTE.delete(dte);
        } else {
          chip.classList.add('active');
          state.selectedDTE.add(dte);
        }
        renderCards();
      });
    });

    // Filters
    document.getElementById('maxDelta').addEventListener('input', e => {
      state.maxDelta = parseFloat(e.target.value);
      document.getElementById('maxDeltaValue').textContent = (state.maxDelta * 100).toFixed(0) + '%';
      renderCards();
    });
    document.getElementById('minAnnualized').addEventListener('input', e => {
      state.minAnnualized = parseFloat(e.target.value);
      document.getElementById('minAnnualizedValue').textContent = (state.minAnnualized * 100).toFixed(0) + '%';
      renderCards();
    });
    document.getElementById('minOI').addEventListener('input', e => {
      state.minOI = parseInt(e.target.value);
      document.getElementById('minOIValue').textContent = state.minOI.toLocaleString();
      renderCards();
    });
    document.getElementById('sortBy').addEventListener('change', e => {
      state.sortBy = e.target.value;
      renderCards();
    });

    // Search box (typeahead)
    const searchInput = document.getElementById('symbolSearch');
    const searchResults = document.getElementById('searchResults');
    let searchTimeout;
    searchInput.addEventListener('input', e => {
      clearTimeout(searchTimeout);
      const q = e.target.value.trim();
      if (!q) { searchResults.hidden = true; searchResults.innerHTML = ''; return; }
      searchTimeout = setTimeout(async () => {
        const matches = await API.searchSymbols(q);
        if (matches.length === 0) {
          searchResults.innerHTML = `<div class="search-result-item caption">没找到「${escapeHtml(q)}」</div>`;
        } else {
          searchResults.innerHTML = matches.map(m => `
            <div class="search-result-item" data-ticker="${escapeHtml(m.ticker)}">
              <span class="ticker">${escapeHtml(m.ticker)}</span>
              <span class="name">${escapeHtml(m.name || '')}</span>
            </div>`).join('');
          searchResults.querySelectorAll('.search-result-item[data-ticker]').forEach(item => {
            item.addEventListener('click', async () => {
              try {
                await watchlistAdd(item.dataset.ticker);
                showToast(`已加入 ${item.dataset.ticker}`);
              } catch (err) {
                showToast('加入失败：' + err.message, 'error');
              }
              searchInput.value = '';
              searchResults.hidden = true;
              renderWatchlist();
              renderCards();
            });
          });
        }
        searchResults.hidden = false;
      }, 120);
    });
    document.addEventListener('click', e => {
      if (!searchInput.contains(e.target) && !searchResults.contains(e.target)) {
        searchResults.hidden = true;
      }
    });

    // Refresh buttons
    async function doRefresh(opts, label) {
      const btn = document.getElementById(opts.btnId);
      const original = btn.textContent;
      btn.disabled = true;
      btn.textContent = '拉取中...';
      try {
        const res = await API.refreshSnapshot({
          strategy: state.strategy,
          tickers: opts.tickers,
          buckets: opts.buckets,
        });
        if (res.ok) {
          await loadStrategy(state.strategy);
          showToast(`${label}：已更新 ${res.rows_count?.toLocaleString() || 0} 条`);
        } else {
          showToast(`${label}失败：${res.message || res.error}`, 'error');
        }
      } catch (err) {
        showToast(err.message, 'error');
      } finally {
        btn.disabled = false;
        btn.textContent = original;
      }
    }
    document.getElementById('btnRefreshCurrent').addEventListener('click', async () => {
      const visible = [...new Set(
        [...document.querySelectorAll('#cardsContainer .card')]
          .map(el => el.dataset.ticker)
      )];
      if (!visible.length) { showToast('当前无可见卡片，先做一次「全量重扫」'); return; }
      const buckets = [...state.selectedDTE];
      await doRefresh({ btnId: 'btnRefreshCurrent', tickers: visible, buckets }, '刷新当前');
    });
    document.getElementById('btnRefreshAll').addEventListener('click', async () => {
      if (!confirm('全量重扫所有 8 档 × 100 股票，预计 15-20 分钟，继续？')) return;
      await doRefresh({ btnId: 'btnRefreshAll', tickers: null, buckets: null }, '全量重扫');
    });

    // Single-card refresh
    document.getElementById('cardsContainer').addEventListener('click', async (e) => {
      const btn = e.target.closest('.card-refresh');
      if (!btn) return;
      const card = btn.closest('.card');
      const ticker = card?.dataset.ticker;
      if (!ticker) return;
      btn.disabled = true;
      btn.style.opacity = '0.5';
      try {
        const res = await API.refreshSnapshot({ strategy: state.strategy, tickers: [ticker] });
        if (res.ok) {
          await loadStrategy(state.strategy);
          showToast(`已更新 ${ticker}`);
        } else {
          showToast(`更新 ${ticker} 失败：${res.message || res.error}`, 'error');
        }
      } catch (err) {
        showToast(err.message, 'error');
      } finally {
        btn.disabled = false;
        btn.style.opacity = '';
      }
    });
  }

  // ---------- Toast ----------
  function showToast(msg, kind = 'ok') {
    let host = document.getElementById('toastHost');
    if (!host) {
      host = document.createElement('div');
      host.id = 'toastHost';
      host.style.cssText = 'position:fixed;bottom:20px;right:20px;z-index:1000;display:flex;flex-direction:column;gap:8px;';
      document.body.appendChild(host);
    }
    const t = document.createElement('div');
    t.textContent = msg;
    t.style.cssText = `padding:10px 16px;border-radius:10px;font-size:13px;box-shadow:0 8px 24px rgba(0,0,0,.12);
                       background:${kind === 'error' ? '#fdecec' : '#fff'};
                       border:1px solid ${kind === 'error' ? '#f4baba' : 'var(--border-gold)'};
                       color:${kind === 'error' ? '#b84a2a' : 'var(--text)'};
                       opacity:0;transform:translateY(8px);transition:all .25s;`;
    host.appendChild(t);
    requestAnimationFrame(() => { t.style.opacity = '1'; t.style.transform = 'translateY(0)'; });
    setTimeout(() => {
      t.style.opacity = '0';
      t.style.transform = 'translateY(8px)';
      setTimeout(() => t.remove(), 250);
    }, 3000);
  }

  // ---------- Auth ----------
  async function ensureAuthenticated() {
    const status = await API.checkAuth();
    if (status.auth_required && !status.authenticated) {
      const next = encodeURIComponent(location.pathname + location.search);
      location.replace(`/login.html?next=${next}`);
      return false;
    }
    state.role = status.role;
    if (status.authenticated) {
      const userEmail = document.getElementById('userEmail');
      const btnLogout = document.getElementById('btnLogout');
      const roleLabel = state.role === 'admin' ? '管理员' : '访客';
      userEmail.textContent = roleLabel;
      userEmail.hidden = false;
      btnLogout.hidden = false;
      btnLogout.addEventListener('click', () => API.logout());
    }
    return true;
  }

  // ---------- Production-vs-local UI ----------
  // 在 production（options.mayimiao.com / *.vercel.app）隐藏刷新按钮，
  // 因为 Vercel 函数 60s 超时，扫描需要 14+ 分钟。改为显示"每日自动更新"提示。
  function isLocalDev() {
    const h = location.hostname;
    return h === 'localhost' || h === '127.0.0.1' || h === '::1';
  }

  function adaptUIForEnvironment() {
    if (isLocalDev()) return;  // 本地保留所有按钮
    // Production: 隐藏顶部刷新按钮 + 替换为状态提示
    const btnCurrent = document.getElementById('btnRefreshCurrent');
    const btnAll = document.getElementById('btnRefreshAll');
    if (btnCurrent) btnCurrent.style.display = 'none';
    if (btnAll) btnAll.style.display = 'none';

    // 在 nav 右上角加一个"每日自动更新"小标签
    const navRight = document.querySelector('.nav-right');
    if (navRight && !document.getElementById('autoUpdateBadge')) {
      const badge = document.createElement('span');
      badge.id = 'autoUpdateBadge';
      badge.style.cssText = `
        font-size: 12px; color: var(--text-dim); letter-spacing: 0.04em;
        padding: 4px 10px; border-radius: 999px;
        background: var(--gold-glow); border: 1px solid var(--border-gold);
        margin-right: 8px;
      `;
      badge.textContent = '每日 6:00 自动更新';
      badge.title = '美股收盘后云端自动扫描，次日早 6:00 北京时间前更新到最新';
      navRight.insertBefore(badge, navRight.firstChild);
    }

    // 卡片右上角的单条刷新按钮也隐藏（避免误点）
    const cardRefreshStyle = document.createElement('style');
    cardRefreshStyle.textContent = '.card-refresh { display: none !important; }';
    document.head.appendChild(cardRefreshStyle);
  }

  // ---------- Init ----------
  async function init() {
    if (!(await ensureAuthenticated())) return;
    bindEvents();
    adaptUIForEnvironment();
    await watchlistInit();
    renderWatchlist();
    await API.ensureMode();
    const mode = API.getMode();
    let cap;
    if (mode === 'remote') {
      cap = state.role === 'admin'
        ? '已连接后端 · 自选股保存在服务器（跨设备同步）'
        : '已连接后端 · 自选股仅本设备保存（访客模式）';
    } else {
      cap = '本地原型模式 · 数据来自 data/ 快照';
    }
    document.getElementById('symbolsCaption').textContent = cap;
    loadStrategy('csp');
  }

  return { init };
})();

document.addEventListener('DOMContentLoaded', App.init);
