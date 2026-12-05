"""POST /api/auth/login — verify shared password, set session cookie."""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from lib.auth import (  # noqa: E402
    make_session_token,
    set_cookie_header_value,
    verify_password,
)


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except Exception:
            return self._json(400, {"error": "invalid_json"})

        password = body.get("password", "")
        if not isinstance(password, str) or not password:
            return self._json(400, {"error": "missing_password"})

        role = verify_password(password)
        if role is None:
            return self._json(401, {"error": "wrong_password"})

        token = make_session_token(role)
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Set-Cookie", set_cookie_header_value(token))
        self.end_headers()
        self.wfile.write(json.dumps({"ok": True, "role": role}).encode("utf-8"))

    def _json(self, code: int, payload: dict):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps(payload).encode("utf-8"))
