"""POST /api/refresh — trigger Tiger API scrape.

Body: {"strategy": "csp", "tickers": ["AAPL"], "buckets": [30]}

⚠️ Phase 5c-2 现状：在本地 dev_server 内能跑通（用您 Mac 上的 Tiger
密钥）。Vercel 部署时**暂未启用**——需要 Phase 5c-3 把私钥放到 Vercel
env vars + 加 auth 校验后才能上线。

为防止意外触发昂贵的 API 调用，本端点目前会校验一个开发环境标识。
"""
from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from lib.api_handlers import trigger_refresh  # noqa: E402
from lib.auth import is_authenticated_from_cookie  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if not is_authenticated_from_cookie(self.headers.get("Cookie", "")):
            return self._error(401, "not_authenticated")

        try:
            length = int(self.headers.get("Content-Length", 0))
            body_raw = self.rfile.read(length) if length > 0 else b"{}"
            body = json.loads(body_raw.decode("utf-8") or "{}")
        except Exception:
            return self._error(400, "invalid_json")

        strategy = (body.get("strategy") or "csp").strip().lower()
        tickers = body.get("tickers")
        buckets = body.get("buckets")

        result = trigger_refresh(strategy=strategy, tickers=tickers, dte_buckets=buckets)
        code = 200 if result.get("ok") else 400
        body_out = json.dumps(result, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body_out)

    def _error(self, code: int, kind: str, msg: str = ""):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(json.dumps({"error": kind, "message": msg}).encode("utf-8"))
