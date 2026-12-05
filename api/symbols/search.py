"""GET /api/symbols/search?q=apple — ETF-filtered ticker search."""
from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from lib.api_handlers import search_symbols  # noqa: E402
from lib.auth import is_authenticated_from_cookie  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if not is_authenticated_from_cookie(self.headers.get("Cookie", "")):
            self.send_response(401)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"error":"not_authenticated"}')
            return
        try:
            qs = parse_qs(urlparse(self.path).query)
            q = (qs.get("q", [""])[0] or "").strip()
            limit = int(qs.get("limit", ["10"])[0] or 10)
            limit = max(1, min(limit, 50))  # clamp
            results = search_symbols(q, limit=limit)
            body = json.dumps({"query": q, "results": results}, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "public, max-age=300")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
        except Exception as e:
            self.send_response(500)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"error": "internal_error", "message": str(e)[:200]}).encode("utf-8"))
