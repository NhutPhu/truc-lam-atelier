"""Dynamic NAPAS VietQR image URL generator (img.vietqr.io — 0 VND)."""
from __future__ import annotations

from urllib.parse import quote

from backend.config import get_settings


def build_vietqr_info(order_code: str, amount_vnd: int) -> dict:
    s = get_settings()
    bank_id = s.VIETQR_BANK_ID
    account_no = s.VIETQR_ACCOUNT_NO
    account_name = s.VIETQR_ACCOUNT_NAME
    template = s.VIETQR_TEMPLATE
    safe_amount = max(0, int(amount_vnd))
    add_info = order_code.strip().upper()

    qr_url = (
        f"https://img.vietqr.io/image/{quote(bank_id)}-{quote(account_no)}-{quote(template)}.png"
        f"?amount={safe_amount}&addInfo={quote(add_info)}&accountName={quote(account_name)}"
    )
    return {
        "bank_id": bank_id,
        "account_no": account_no,
        "account_name": account_name,
        "amount": safe_amount,
        "transfer_content": add_info,
        "qr_url": qr_url,
    }
