"""HMAC-SHA256 Bearer tokens (Admin + Customer) and stdlib scrypt password hashing."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time

from fastapi import Header, HTTPException, Request

from backend.config import get_settings

TOKEN_TTL_SECONDS = 86400        # 24 hours for Admin
USER_TOKEN_TTL_SECONDS = 604800  # 7 days for Customer
ADMIN_DEVICE_COOKIE = "neptre_admin_device"
ADMIN_DEVICE_TTL_SECONDS = 30 * 86400  # 30 days per authorized Admin device


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    pad = "=" * ((4 - len(encoded) % 4) % 4)
    return base64.urlsafe_b64decode(encoded + pad)


def hash_password(password: str) -> str:
    """Hash password with per-user 16-byte random salt using stdlib hashlib.scrypt."""
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${_b64url_encode(salt)}${_b64url_encode(dk)}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_b64, dk_b64 = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = _b64url_decode(salt_b64)
        expected_dk = _b64url_decode(dk_b64)
        actual_dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=len(expected_dk))
        return hmac.compare_digest(actual_dk, expected_dk)
    except Exception:
        return False


def _sign_payload(payload: dict, secret: str | None = None) -> str:
    sec = (secret or get_settings().SECRET_KEY).encode("utf-8")
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    sig = hmac.new(sec, payload_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{payload_b64}.{_b64url_encode(sig)}"


def _verify_payload(token: str, secret: str | None = None) -> dict:
    sec = (secret or get_settings().SECRET_KEY).encode("utf-8")
    parts = token.split(".")
    if len(parts) != 2:
        raise HTTPException(status_code=401, detail="Token xác thực không hợp lệ.")
    payload_b64, sig_b64 = parts
    try:
        payload_bytes = payload_b64.encode("ascii")
        sig_bytes = sig_b64.encode("ascii")
    except UnicodeEncodeError as exc:
        raise HTTPException(status_code=401, detail="Token xác thực không hợp lệ.") from exc
    expected_sig = _b64url_encode(
        hmac.new(sec, payload_bytes, hashlib.sha256).digest()
    ).encode("ascii")
    if not hmac.compare_digest(sig_bytes, expected_sig):
        raise HTTPException(status_code=401, detail="Phiên đăng nhập không hợp lệ.")
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Token xác thực bị lỗi.") from exc

    if int(payload.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=401, detail="Phiên đăng nhập đã hết hạn. Vui lòng đăng nhập lại.")
    return payload


def create_admin_token(secret: str | None = None, username: str = "admin") -> str:
    return _sign_payload(
        {"sub": username, "role": "admin", "exp": int(time.time()) + TOKEN_TTL_SECONDS},
        secret=secret,
    )


def verify_admin_token(token: str, secret: str | None = None) -> dict:
    payload = _verify_payload(token, secret=secret)
    if payload.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Bạn không có quyền quản trị viên.")
    return payload


def create_user_token(user_id: int, email: str, secret: str | None = None) -> str:
    return _sign_payload(
        {"uid": int(user_id), "sub": email, "role": "customer", "exp": int(time.time()) + USER_TOKEN_TTL_SECONDS},
        secret=secret,
    )


def verify_user_token(token: str, secret: str | None = None) -> dict:
    payload = _verify_payload(token, secret=secret)
    if payload.get("role") != "customer" or not payload.get("uid"):
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập tài khoản khách hàng.")
    return payload


def verify_admin_credentials(username: str, password: str) -> bool:
    settings = get_settings()
    user_ok = hmac.compare_digest(username.strip().encode("utf-8"), b"admin")
    pass_ok = hmac.compare_digest(password.encode("utf-8"), settings.ADMIN_PASSWORD.encode("utf-8"))
    return user_ok and pass_ok


def is_admin_device_gate_active() -> bool:
    return bool(get_settings().ADMIN_DEVICE_KEY)


def _device_signing_secret() -> bytes:
    s = get_settings()
    return f"dev:{s.ADMIN_DEVICE_KEY}:{s.SECRET_KEY}".encode("utf-8")


def verify_admin_device_key(key: str | None) -> bool:
    expected = get_settings().ADMIN_DEVICE_KEY
    if not expected or not key:
        return False
    return hmac.compare_digest(key.strip().encode("utf-8"), expected.encode("utf-8"))


def create_admin_device_cookie() -> str:
    exp = int(time.time()) + ADMIN_DEVICE_TTL_SECONDS
    body = f"v1.{exp}"
    sig = hmac.new(_device_signing_secret(), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def verify_admin_device_cookie(cookie_value: str | None) -> bool:
    if not is_admin_device_gate_active():
        return True
    if not cookie_value:
        return False
    parts = cookie_value.strip().split(".")
    if len(parts) != 3 or parts[0] != "v1":
        return False
    ver, exp_str, sig_hex = parts
    try:
        exp = int(exp_str)
    except ValueError:
        return False
    if exp < int(time.time()):
        return False
    body = f"{ver}.{exp_str}"
    expected_sig = hmac.new(_device_signing_secret(), body.encode("ascii"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig_hex.encode("ascii", errors="ignore"), expected_sig.encode("ascii"))


def is_request_admin_device_authorized(request: Request) -> bool:
    if not is_admin_device_gate_active():
        return True
    return verify_admin_device_cookie(request.cookies.get(ADMIN_DEVICE_COOKIE))


def require_admin(
    authorization: str | None = Header(default=None),
    request: Request = None,  # type: ignore[assignment]
) -> str:
    if request is not None and not is_request_admin_device_authorized(request):
        raise HTTPException(status_code=404, detail="Không tìm thấy trang yêu cầu.")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập quản trị viên.")
    token = authorization[7:].strip()
    payload = verify_admin_token(token)
    return str(payload.get("sub", "admin"))


def require_customer(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Vui lòng đăng nhập để tiếp tục.")
    token = authorization[7:].strip()
    return verify_user_token(token)


def optional_customer(authorization: str | None = Header(default=None)) -> dict | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization[7:].strip()
    try:
        return verify_user_token(token)
    except HTTPException:
        return None
