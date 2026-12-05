"""GET /api/snapshot?strategy=csp — return latest snapshot."""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# Make project root importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from lib.api_handlers import get_snapshot  # noqa: E402
from lib.auth import is_authenticated_from_cookie  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not is_authenticated_from_cookie(self.headers.get("Cookie", "")):
            return self._error(401, "not_authenticated")
        try:
            qs = parse_qs(urlparse(self.path).query)
            strategy = (qs.get("strategy", ["csp"])[0] or "csp").strip().lower()
            data = get_snapshot(strategy)
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "public, max-age=60")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
        except Exception as e:
            self._error(500, "internal_error", str(e)[:200])

    def _error(self, code: int, kind: str, msg: str = ""):
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps({"error": kind, "message": msg}).encode("utf-8"))
