"""GET /api/auth/me — check current session status."""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from lib.auth import auth_enabled, get_role_from_cookie  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        cookie = self.headers.get("Cookie", "")
        role = get_role_from_cookie(cookie)
        body = {
            "authenticated": role is not None,
            "auth_required": auth_enabled(),
            "role": role,
        }
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(json.dumps(body).encode("utf-8"))
