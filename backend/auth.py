"""Stateless HMAC-SHA256 Bearer authentication for Admin Dashboard."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time

from fastapi import Header, HTTPException

from backend.config import get_settings

TOKEN_TTL_SECONDS = 86400  # 24 hours


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    pad = "=" * ((4 - len(encoded) % 4) % 4)
    return base64.urlsafe_b64decode(encoded + pad)


def create_admin_token(secret: str | None = None, username: str = "admin") -> str:
    sec = (secret or get_settings().SECRET_KEY).encode("utf-8")
    payload = {"sub": username, "exp": int(time.time()) + TOKEN_TTL_SECONDS}
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(sec, payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def verify_admin_token(token: str, secret: str | None = None) -> dict:
    sec = (secret or get_settings().SECRET_KEY).encode("utf-8")
    parts = token.split(".")
    if len(parts) != 2:
        raise HTTPException(status_code=401, detail="Token quản trị không hợp lệ.")
    payload_b64, sig_b64 = parts
    expected_sig = _b64url_encode(
        hmac.new(sec, payload_b64.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(sig_b64, expected_sig):
        raise HTTPException(status_code=401, detail="Phiên quản trị không hợp lệ.")
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Token quản trị bị lỗi.") from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=401, detail="Phiên quản trị đã hết hạn. Vui lòng đăng nhập lại.")
    return payload


def verify_admin_credentials(username: str, password: str) -> bool:
    settings = get_settings()
    user_ok = hmac.compare_digest(username.strip().encode("utf-8"), b"admin")
    pass_ok = hmac.compare_digest(password.encode("utf-8"), settings.ADMIN_PASSWORD.encode("utf-8"))
    return user_ok and pass_ok


def require_admin(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập quản trị viên.")
    token = authorization[7:].strip()
    payload = verify_admin_token(token)
    return str(payload.get("sub", "admin"))
