"""VNPay Sandbox API 2.1.0 HMAC-SHA512 signing, verification, and built-in signed Simulator helper."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus, urlencode
from zoneinfo import ZoneInfo

from backend.config import get_settings

try:
    VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
except Exception:
    VN_TZ = timezone(timedelta(hours=7))

VNPAY_RESPONSE_MESSAGES = {
    "00": "Giao dịch thành công.",
    "07": "Trừ tiền thành công nhưng giao dịch bị nghi ngờ.",
    "09": "Thẻ/Tài khoản chưa đăng ký dịch vụ InternetBanking.",
    "10": "Xác thực thông tin thẻ/tài khoản không đúng quá 3 lần.",
    "11": "Đã hết hạn chờ thanh toán (10 phút).",
    "12": "Thẻ/Tài khoản bị khóa.",
    "13": "Nhập sai mật khẩu OTP xác thực giao dịch.",
    "24": "Khách hàng đã hủy giao dịch thanh toán.",
    "51": "Tài khoản không đủ số dư để thực hiện giao dịch.",
    "65": "Tài khoản đã vượt quá hạn mức giao dịch trong ngày.",
    "75": "Ngân hàng thanh toán đang bảo trì.",
    "79": "Nhập sai mật khẩu thanh toán quá số lần quy định.",
    "99": "Giao dịch chưa hoàn tất hoặc có lỗi từ cổng thanh toán.",
}


def vnpay_response_message(code: str | None) -> str:
    return VNPAY_RESPONSE_MESSAGES.get((code or "").strip(), "Giao dịch thanh toán chưa hoàn tất.")


def is_vnpay_live_configured() -> bool:
    s = get_settings()
    return bool(s.VNP_TMN_CODE and s.VNP_HASH_SECRET)


def is_simulator_enabled() -> bool:
    """Simulator is ONLY allowed when neither live VNPay credential is set."""
    s = get_settings()
    return not s.VNP_TMN_CODE and not s.VNP_HASH_SECRET


def _simulator_secret() -> str:
    return f"sim_{get_settings().SECRET_KEY}"


def active_signing_secret() -> str:
    s = get_settings()
    return s.VNP_HASH_SECRET if is_vnpay_live_configured() else _simulator_secret()


def make_txn_ref(order_code: str) -> str:
    """Create unique per-attempt VNPay TxnRef: `{order_code}_{HHMMSS}{2-hex}` (VNPay requires unique daily TxnRef)."""
    ts = datetime.now(VN_TZ).strftime("%H%M%S")
    rand = secrets.token_hex(2).upper()
    return f"{order_code}_{ts}{rand}"


def extract_order_code(vnp_txn_ref: str) -> str:
    return (vnp_txn_ref or "").strip().split("_", 1)[0].upper()


def _build_hash_data(params: dict[str, str]) -> str:
    sorted_items = sorted(
        (k, str(v))
        for k, v in params.items()
        if k.startswith("vnp_") and k not in ("vnp_SecureHash", "vnp_SecureHashType") and v is not None and str(v) != ""
    )
    return "&".join(f"{k}={quote_plus(v)}" for k, v in sorted_items)


def sign_vnpay_params(params: dict[str, str], hash_secret: str) -> str:
    hash_data = _build_hash_data(params)
    return hmac.new(hash_secret.encode("utf-8"), hash_data.encode("utf-8"), hashlib.sha512).hexdigest()


def verify_vnpay_signature(params: dict[str, str], hash_secret: str | None = None) -> bool:
    received = str(params.get("vnp_SecureHash") or "").strip().lower()
    if not received:
        return False
    secret = hash_secret if hash_secret is not None else active_signing_secret()
    expected = sign_vnpay_params(params, secret).lower()
    return hmac.compare_digest(received.encode("utf-8"), expected.encode("utf-8"))


def build_vnpay_payment_url(
    order_code: str,
    txn_ref: str,
    amount_vnd: int,
    client_ip: str,
    return_url: str,
    tmn_code: str | None = None,
    hash_secret: str | None = None,
    payment_url: str | None = None,
) -> str:
    settings = get_settings()
    tmn = tmn_code or settings.VNP_TMN_CODE
    secret = hash_secret or settings.VNP_HASH_SECRET
    base_url = payment_url or settings.VNP_PAYMENT_URL

    now_vn = datetime.now(VN_TZ)
    expire_vn = now_vn + timedelta(minutes=10)
    safe_ip = client_ip if client_ip and ":" not in client_ip else "127.0.0.1"

    params = {
        "vnp_Version": "2.1.0",
        "vnp_Command": "pay",
        "vnp_TmnCode": tmn,
        "vnp_Amount": str(int(amount_vnd) * 100),
        "vnp_CurrCode": "VND",
        "vnp_TxnRef": txn_ref,
        "vnp_OrderInfo": f"Thanh toan don hang {order_code}",
        "vnp_OrderType": "other",
        "vnp_Locale": "vn",
        "vnp_ReturnUrl": return_url,
        "vnp_IpAddr": safe_ip,
        "vnp_CreateDate": now_vn.strftime("%Y%m%d%H%M%S"),
        "vnp_ExpireDate": expire_vn.strftime("%Y%m%d%H%M%S"),
    }
    hash_data = _build_hash_data(params)
    secure_hash = sign_vnpay_params(params, secret)
    return f"{base_url}?{hash_data}&vnp_SecureHash={secure_hash}"


def build_simulator_url(base_url: str, order_code: str, txn_ref: str, amount_vnd: int) -> str:
    """Build signed URL to built-in VNPay Sandbox Simulator page when real keys are not yet configured."""
    secret = _simulator_secret()
    sig = hmac.new(secret.encode("utf-8"), f"{order_code}:{txn_ref}:{amount_vnd}".encode("utf-8"), hashlib.sha256).hexdigest()
    qs = urlencode({"code": order_code, "txn_ref": txn_ref, "amount": str(amount_vnd), "sig": sig})
    prefix = base_url.rstrip("/") if base_url else ""
    return f"{prefix}/payment-sandbox.html?{qs}"


def verify_simulator_token(order_code: str, txn_ref: str, amount_vnd: int, sig: str) -> bool:
    secret = _simulator_secret()
    expected = hmac.new(secret.encode("utf-8"), f"{order_code}:{txn_ref}:{amount_vnd}".encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest((sig or "").encode("utf-8"), expected.encode("utf-8"))


def build_signed_return_callback_url(
    base_url: str,
    txn_ref: str,
    amount_vnd: int,
    response_code: str = "00",
    transaction_no: str | None = None,
) -> str:
    """Sign a real VNPay-format return query using HMAC-SHA512 for the built-in Sandbox Simulator."""
    now_vn = datetime.now(VN_TZ).strftime("%Y%m%d%H%M%S")
    txn_no = transaction_no or f"SIM{now_vn[-8:]}"
    params = {
        "vnp_TmnCode": get_settings().VNP_TMN_CODE or "SANDBOXSIM",
        "vnp_Amount": str(int(amount_vnd) * 100),
        "vnp_BankCode": "NCB",
        "vnp_BankTranNo": f"VNP{txn_no}",
        "vnp_CardType": "ATM",
        "vnp_OrderInfo": f"Thanh toan don hang {extract_order_code(txn_ref)}",
        "vnp_PayDate": now_vn,
        "vnp_ResponseCode": response_code,
        "vnp_TransactionNo": txn_no,
        "vnp_TransactionStatus": response_code,
        "vnp_TxnRef": txn_ref,
    }
    hash_data = _build_hash_data(params)
    secure_hash = sign_vnpay_params(params, active_signing_secret())
    prefix = base_url.rstrip("/") if base_url else ""
    return f"{prefix}/api/payments/vnpay/return?{hash_data}&vnp_SecureHash={secure_hash}"
