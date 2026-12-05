"""POST /api/auth/logout — clear session cookie."""
from __future__ import annotations

import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from lib.auth import clear_cookie_header_value  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Set-Cookie", clear_cookie_header_value())
        self.end_headers()
        self.wfile.write(b'{"ok":true}')
