"""GET/POST /api/watchlist — server-side watchlist for admin role.

GET  → {"watchlist": ["AAPL", ...]}
POST {"action": "add"|"remove", "ticker": "AAPL"} → {"ok": True, "watchlist": [...]}

Guests (and unauthenticated callers) get 403 — they should keep their
watchlist in browser localStorage.
"""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from lib.api_handlers import (  # noqa: E402
    add_user_watchlist,
    get_user_watchlist,
    remove_user_watchlist,
)
from lib.auth import ROLE_ADMIN, get_role_from_cookie  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        role = get_role_from_cookie(self.headers.get("Cookie", ""))
        if role is None:
            return self._json(401, {"error": "not_authenticated"})
        if role != ROLE_ADMIN:
            return self._json(403, {"error": "admin_only"})
        return self._json(200, {"watchlist": get_user_watchlist(role)})

    def do_POST(self):
        role = get_role_from_cookie(self.headers.get("Cookie", ""))
        if role is None:
            return self._json(401, {"error": "not_authenticated"})
        if role != ROLE_ADMIN:
            return self._json(403, {"error": "admin_only"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except Exception:
            return self._json(400, {"error": "invalid_json"})
        action = body.get("action")
        ticker = body.get("ticker", "")
        if action == "add":
            return self._json(200, add_user_watchlist(role, ticker))
        if action == "remove":
            return self._json(200, remove_user_watchlist(role, ticker))
        return self._json(400, {"error": "invalid_action"})

    def _json(self, code: int, payload: dict):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(json.dumps(payload, ensure_ascii=False).encode("utf-8"))
