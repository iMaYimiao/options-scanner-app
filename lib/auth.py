"""Shared-password authentication with two roles.

Two env vars define passwords:
  ADMIN_PASSWORD — 管理员。能在服务器端持久化自选股，跨设备同步
  APP_PASSWORD   — 访客（朋友圈/客户）。自选股仅存浏览器 localStorage

If both are set, login tries ADMIN first then APP. If only one is set,
only that role is available. If neither, auth gate is OFF (dev mode).

Session cookie format: <role>.<timestamp>.<hmac>

  role      ∈ {"admin", "guest"}
  timestamp = unix seconds when login happened
  hmac      = HMAC-SHA256(APP_SECRET, "<role>.<timestamp>") base64url

Phase 5c-4 (later) can swap to Supabase by replacing this module.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time

ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "").strip()
APP_PASSWORD = os.getenv("APP_PASSWORD", "").strip()
APP_SECRET = os.getenv("APP_SECRET", "").strip()
if not APP_SECRET:
    # 未配置 APP_SECRET 时用进程级随机密钥：重启后旧会话失效，
    # 但绝不会退回到一个写死在代码里的固定值（那等于所有人的 Cookie 都能伪造）。
    APP_SECRET = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")

SESSION_DAYS = 30
COOKIE_NAME = "session"

ROLE_ADMIN = "admin"
ROLE_GUEST = "guest"
VALID_ROLES = (ROLE_ADMIN, ROLE_GUEST)


# ---------------------- helpers ----------------------
def _b64u_enc(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64u_dec(s: str) -> bytes:
    pad = "=" * ((4 - len(s) % 4) % 4)
    return base64.urlsafe_b64decode(s + pad)


def _hmac(payload: str) -> bytes:
    return hmac.new(APP_SECRET.encode(), payload.encode("utf-8"), hashlib.sha256).digest()


# ---------------------- public API ----------------------
def auth_enabled() -> bool:
    """True if any password is set (i.e. auth gate is on)."""
    return bool(ADMIN_PASSWORD or APP_PASSWORD)


def admin_enabled() -> bool:
    return bool(ADMIN_PASSWORD)


def verify_password(plain: str) -> str | None:
    """Constant-time check. Returns role ("admin" / "guest") or None."""
    if not plain:
        return None
    plain_b = plain.encode("utf-8")
    # Try admin first (highest privilege wins)
    if ADMIN_PASSWORD and hmac.compare_digest(plain_b, ADMIN_PASSWORD.encode("utf-8")):
        return ROLE_ADMIN
    if APP_PASSWORD and hmac.compare_digest(plain_b, APP_PASSWORD.encode("utf-8")):
        return ROLE_GUEST
    return None


def make_session_token(role: str, now_ts: int | None = None) -> str:
    """Format: <role>.<unix-seconds>.<base64url-hmac>"""
    if role not in VALID_ROLES:
        raise ValueError(f"invalid role: {role!r}")
    now_ts = now_ts if now_ts is not None else int(time.time())
    payload = f"{role}.{now_ts}"
    return f"{payload}.{_b64u_enc(_hmac(payload))}"


def verify_session_token(token: str, now_ts: int | None = None) -> str | None:
    """Returns role (str) if valid + not expired, else None."""
    if not token or token.count(".") != 2:
        return None
    role, ts_str, sig_b64 = token.split(".")
    if role not in VALID_ROLES:
        return None
    payload = f"{role}.{ts_str}"
    try:
        sig = _b64u_dec(sig_b64)
    except Exception:
        return None
    if not hmac.compare_digest(sig, _hmac(payload)):
        return None
    try:
        ts = int(ts_str)
    except ValueError:
        return None
    age_seconds = (now_ts if now_ts is not None else int(time.time())) - ts
    if 0 <= age_seconds <= SESSION_DAYS * 86400:
        return role
    return None


def parse_cookie(cookie_header: str) -> str | None:
    if not cookie_header:
        return None
    for part in cookie_header.split(";"):
        k, _, v = part.strip().partition("=")
        if k == COOKIE_NAME and v:
            return v
    return None


def get_role_from_cookie(cookie_header: str | None) -> str | None:
    """Returns role string, or None if not authenticated.

    When auth is disabled (no passwords set), returns 'admin' (dev mode).
    """
    if not auth_enabled():
        return ROLE_ADMIN  # dev convenience: full access locally without env
    token = parse_cookie(cookie_header or "")
    return verify_session_token(token) if token else None


def is_authenticated_from_cookie(cookie_header: str | None) -> bool:
    return get_role_from_cookie(cookie_header) is not None


def set_cookie_header_value(token: str, secure: bool = True) -> str:
    max_age = SESSION_DAYS * 86400
    parts = [
        f"{COOKIE_NAME}={token}",
        "Path=/",
        f"Max-Age={max_age}",
        "HttpOnly",
        "SameSite=Lax",
    ]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def clear_cookie_header_value(secure: bool = True) -> str:
    parts = [
        f"{COOKIE_NAME}=",
        "Path=/",
        "Max-Age=0",
        "HttpOnly",
        "SameSite=Lax",
    ]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


# ---------- Backwards-compatibility shims (Phase 5c-3 v1 names) ----------
def password_required() -> bool:
    return auth_enabled()
