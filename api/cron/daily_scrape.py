"""GET /api/cron/daily_scrape — daily Vercel cron entry point.

Phase 5c-2 stub. Wired in Phase 5c-3 with:
  - Supabase write
  - Notification (email if scrape fails)
  - vercel.json crons schedule
"""
from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(501)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.end_headers()
        self.wfile.write(json.dumps({
            "status": "not_implemented",
            "phase": "5c-2",
            "message": "Daily cron will be implemented in Phase 5c-3 alongside Supabase backend",
        }).encode("utf-8"))
