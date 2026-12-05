/* ============================================================
   API client
   - Tries /api/* first (works under dev_server.py & Vercel)
   - Falls back to /data/*.json (works under plain `python -m http.server`)
   ============================================================ */

const API = (() => {
  // Detect mode by probing /api/snapshot once at boot
  let MODE = 'unknown';   // 'remote' (api/) | 'local' (mock json)
  let modeReady = (async () => {
    try {
      const res = await fetch('/api/snapshot?strategy=csp', { method: 'GET' });
      if (res.ok) {
        MODE = 'remote';
      } else {
        MODE = 'local';
      }
    } catch {
      MODE = 'local';
    }
    console.log('[api] mode =', MODE);
  })();

  async function ensureMode() {
    await modeReady;
    return MODE;
  }

  function _redirectToLogin() {
    const next = encodeURIComponent(location.pathname + location.search);
    location.replace(`/login.html?next=${next}`);
  }

  async function _fetchOrRedirect(url, opts = {}) {
    const res = await fetch(url, opts);
    if (res.status === 401) {
      _redirectToLogin();
      throw new Error('not_authenticated');
    }
    return res;
  }

  async function loadSnapshot(strategy) {
    const mode = await ensureMode();
    if (mode === 'remote') {
      const res = await _fetchOrRedirect(`/api/snapshot?strategy=${encodeURIComponent(strategy)}`);
      if (!res.ok) throw new Error(`API error ${res.status}`);
      return await res.json();
    }
    // local mode (no backend)
    const res = await fetch(`data/snapshot_${strategy}.json`);
    if (!res.ok) throw new Error(`Mock data not found for ${strategy}`);
    return await res.json();
  }

  async function searchSymbols(query) {
    if (!query) return [];
    const mode = await ensureMode();
    if (mode === 'remote') {
      const res = await _fetchOrRedirect(`/api/symbols/search?q=${encodeURIComponent(query)}`);
      if (!res.ok) return [];
      const data = await res.json();
      return data.results || [];
    }
    // Local fallback: tiny static list
    const popular = [
      ['AAPL', 'Apple Inc.'], ['MSFT', 'Microsoft Corp.'],
      ['NVDA', 'NVIDIA Corp.'], ['TSLA', 'Tesla Inc.'],
      ['GOOGL', 'Alphabet Inc.'], ['META', 'Meta Platforms'],
      ['AMZN', 'Amazon.com'], ['AMD', 'Advanced Micro Devices'],
      ['NFLX', 'Netflix Inc.'], ['AVGO', 'Broadcom Inc.'],
      ['PLTR', 'Palantir'], ['HOOD', 'Robinhood'],
      ['COIN', 'Coinbase'], ['CRWD', 'CrowdStrike'],
      ['SNOW', 'Snowflake'], ['NET', 'Cloudflare'],
      ['SHOP', 'Shopify'], ['SQ', 'Block Inc.'],
      ['UBER', 'Uber'], ['ABNB', 'Airbnb'],
    ];
    const q = query.toUpperCase();
    return popular
      .filter(([t, n]) => t.startsWith(q) || n.toUpperCase().includes(q))
      .slice(0, 10)
      .map(([ticker, name]) => ({ ticker, name }));
  }

  async function refreshSnapshot({ strategy, tickers, buckets }) {
    const mode = await ensureMode();
    if (mode !== 'remote') {
      throw new Error('refresh 需要后端 API（请用 python dev_server.py 启动）');
    }
    const res = await _fetchOrRedirect('/api/refresh', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ strategy, tickers, buckets }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || err.message || err.error || `API error ${res.status}`);
    }
    return await res.json();
  }

  async function checkAuth() {
    try {
      const res = await fetch('/api/auth/me');
      // 404 = 没有后端（纯静态预览模式）：不要求登录，直接看样本数据
      if (res.status === 404) return { authenticated: false, auth_required: false, role: null };
      if (!res.ok) return { authenticated: false, auth_required: true, role: null };
      return await res.json();
    } catch {
      return { authenticated: false, auth_required: false, role: null };
    }
  }

  async function logout() {
    try { await fetch('/api/auth/logout', { method: 'POST' }); } catch {}
    location.replace('/login.html');
  }

  // ----- Watchlist (admin: server-side, guest: caller falls back to localStorage) -----
  async function getWatchlist() {
    const res = await _fetchOrRedirect('/api/watchlist');
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || err.error || `${res.status}`);
    }
    const data = await res.json();
    return data.watchlist || [];
  }

  async function addToWatchlist(ticker) {
    const res = await _fetchOrRedirect('/api/watchlist', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'add', ticker }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || err.error || `${res.status}`);
    }
    const data = await res.json();
    return data.watchlist || [];
  }

  async function removeFromWatchlist(ticker) {
    const res = await _fetchOrRedirect('/api/watchlist', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'remove', ticker }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || err.error || `${res.status}`);
    }
    const data = await res.json();
    return data.watchlist || [];
  }

  function getMode() { return MODE; }

  return {
    loadSnapshot, searchSymbols, refreshSnapshot,
    checkAuth, logout,
    getWatchlist, addToWatchlist, removeFromWatchlist,
    ensureMode, getMode,
  };
})();
