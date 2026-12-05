"""Local dev server — same routes / auth model as Vercel deployment.

Run:
    python dev_server.py

Then open http://localhost:3030/

Auth:
  - If APP_PASSWORD env var is set → real auth (must POST /api/auth/login first)
  - If APP_PASSWORD is unset → all endpoints open (developer convenience only)
"""
from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from fastapi import Cookie, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from lib.api_handlers import (
    add_user_watchlist,
    get_snapshot,
    get_user_watchlist,
    remove_user_watchlist,
    search_symbols,
    trigger_refresh,
)
from lib.auth import (
    ROLE_ADMIN,
    auth_enabled,
    clear_cookie_header_value,
    get_role_from_cookie,
    is_authenticated_from_cookie,
    make_session_token,
    set_cookie_header_value,
    verify_password,
)

PROJECT_ROOT = Path(__file__).parent
PUBLIC_DIR = PROJECT_ROOT / "public"

app = FastAPI(title="Options Scanner Dev Server")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3030", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ============================================================
#                   AUTH dependency
# ============================================================
def require_auth(request: Request):
    cookie = request.headers.get("cookie", "")
    if not is_authenticated_from_cookie(cookie):
        raise HTTPException(status_code=401, detail="not_authenticated")
    return True


# ============================================================
#                   AUTH endpoints
# ============================================================
@app.post("/api/auth/login")
async def auth_login(request: Request):
    body = await request.json()
    password = body.get("password", "")
    if not isinstance(password, str) or not password:
        raise HTTPException(status_code=400, detail="missing_password")
    role = verify_password(password)
    if role is None:
        raise HTTPException(status_code=401, detail="wrong_password")
    token = make_session_token(role)
    is_https = request.url.scheme == "https"
    cookie_val = set_cookie_header_value(token, secure=is_https)
    response = JSONResponse(content={"ok": True, "role": role})
    response.headers["Set-Cookie"] = cookie_val
    return response


@app.post("/api/auth/logout")
async def auth_logout(request: Request):
    is_https = request.url.scheme == "https"
    response = JSONResponse(content={"ok": True})
    response.headers["Set-Cookie"] = clear_cookie_header_value(secure=is_https)
    return response


@app.get("/api/auth/me")
async def auth_me(request: Request):
    cookie = request.headers.get("cookie", "")
    role = get_role_from_cookie(cookie)
    return {
        "authenticated": role is not None,
        "auth_required": auth_enabled(),
        "role": role,
    }


# ============================================================
#                   WATCHLIST (admin only)
# ============================================================
def _require_admin(request: Request) -> str:
    role = get_role_from_cookie(request.headers.get("cookie", ""))
    if role is None:
        raise HTTPException(status_code=401, detail="not_authenticated")
    if role != ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="admin_only")
    return role


@app.get("/api/watchlist")
def watchlist_get(request: Request):
    role = _require_admin(request)
    return {"watchlist": get_user_watchlist(role)}


@app.post("/api/watchlist")
async def watchlist_post(request: Request):
    role = _require_admin(request)
    body = await request.json()
    action = body.get("action")
    ticker = body.get("ticker", "")
    if action == "add":
        return add_user_watchlist(role, ticker)
    if action == "remove":
        return remove_user_watchlist(role, ticker)
    raise HTTPException(status_code=400, detail="invalid_action")


# ============================================================
#                   PROTECTED endpoints
# ============================================================
@app.get("/api/snapshot")
def snapshot(strategy: str = "csp", _=None):
    # _ is a placeholder so we can add Depends() if needed
    return get_snapshot(strategy)


@app.get("/api/symbols/search")
def symbols(q: str = "", limit: int = 10):
    limit = max(1, min(int(limit), 50))
    return {"query": q, "results": search_symbols(q, limit=limit)}


@app.post("/api/refresh")
async def refresh(request: Request):
    body = await request.json()
    strategy = (body.get("strategy") or "csp").strip().lower()
    tickers = body.get("tickers")
    buckets = body.get("buckets")
    result = trigger_refresh(strategy=strategy, tickers=tickers, dte_buckets=buckets)
    if not result.get("ok"):
        return JSONResponse(status_code=400, content=result)
    return result


# ============================================================
#       Auth middleware (gate on /api/* except /api/auth/*)
# ============================================================
@app.middleware("http")
async def auth_gate(request: Request, call_next):
    path = request.url.path
    # Public endpoints
    if path.startswith("/api/auth/"):
        return await call_next(request)
    # Protected /api/* endpoints
    if path.startswith("/api/"):
        cookie = request.headers.get("cookie", "")
        if not is_authenticated_from_cookie(cookie):
            return JSONResponse(status_code=401, content={"error": "not_authenticated"})
    return await call_next(request)


# ============================================================
#                   STATIC FRONTEND
# ============================================================
@app.get("/options")
@app.get("/options/")
def options_root():
    return FileResponse(PUBLIC_DIR / "index.html")


# Serve static files (including /login.html) from public/
app.mount("/", StaticFiles(directory=PUBLIC_DIR, html=True), name="public")


# ============================================================
#                          MAIN
# ============================================================
if __name__ == "__main__":
    from lib.auth import ADMIN_PASSWORD, APP_PASSWORD
    port = int(os.getenv("PORT", "3030"))
    if not auth_enabled():
        pw_status = "⚠  AUTH OFF (no passwords set; dev open mode)"
    else:
        bits = []
        if ADMIN_PASSWORD: bits.append("ADMIN")
        if APP_PASSWORD: bits.append("GUEST")
        pw_status = f"✓ AUTH ON  ·  roles: {' + '.join(bits)}"
    print("=" * 64)
    print("Options Scanner — Local Dev Server")
    print("=" * 64)
    print(f"  Frontend:    http://localhost:{port}/options")
    print(f"  Login:       http://localhost:{port}/login.html")
    print(f"  Auth:        {pw_status}")
    print(f"  Override port: PORT=4000 python dev_server.py")
    print("=" * 64)
    uvicorn.run(app, host="0.0.0.0", port=port, log_level="info")
