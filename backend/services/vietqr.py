"""Dynamic NAPAS VietQR image URL generator (img.vietqr.io — 0 VND) with runtime Admin DB override."""
from __future__ import annotations

from urllib.parse import quote

from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.models import AppSetting

VIETQR_ALLOWED_TEMPLATES = ("compact2", "compact", "qr_only", "print")


def get_runtime_vietqr_settings(db: Session | None = None) -> dict[str, str]:
    """Read VietQR bank account from DB `app_settings` (saved via Admin UI), falling back to `.env`."""
    s = get_settings()
    bank_id = s.VIETQR_BANK_ID
    account_no = s.VIETQR_ACCOUNT_NO
    account_name = s.VIETQR_ACCOUNT_NAME
    template = s.VIETQR_TEMPLATE

    if db is not None:
        rows = {
            r.key: (r.value or "").strip()
            for r in db.query(AppSetting)
            .filter(
                AppSetting.key.in_(
                    ("vietqr_bank_id", "vietqr_account_no", "vietqr_account_name", "vietqr_template")
                )
            )
            .all()
        }
        if rows.get("vietqr_bank_id"):
            bank_id = rows["vietqr_bank_id"].upper()
        if rows.get("vietqr_account_no"):
            account_no = rows["vietqr_account_no"]
        if rows.get("vietqr_account_name"):
            account_name = rows["vietqr_account_name"].upper()
        if rows.get("vietqr_template") in VIETQR_ALLOWED_TEMPLATES:
            template = rows["vietqr_template"]

    return {
        "vietqr_bank_id": bank_id,
        "vietqr_account_no": account_no,
        "vietqr_account_name": account_name,
        "vietqr_template": template,
    }


def build_vietqr_info(order_code: str, amount_vnd: int, db: Session | None = None) -> dict:
    cfg = get_runtime_vietqr_settings(db)
    bank_id = cfg["vietqr_bank_id"]
    account_no = cfg["vietqr_account_no"]
    account_name = cfg["vietqr_account_name"]
    template = cfg["vietqr_template"]
    safe_amount = max(0, int(amount_vnd))
    add_info = order_code.strip().upper()

    qr_url = (
        f"https://img.vietqr.io/image/{quote(bank_id, safe='')}-{quote(account_no, safe='')}-{quote(template, safe='')}.png"
        f"?amount={safe_amount}&addInfo={quote(add_info, safe='')}&accountName={quote(account_name, safe='')}"
    )
    return {
        "bank_id": bank_id,
        "account_no": account_no,
        "account_name": account_name,
        "template": template,
        "amount": safe_amount,
        "transfer_content": add_info,
        "qr_url": qr_url,
    }


def build_refund_vietqr_url(
    bank_id: str,
    account_no: str,
    account_name: str,
    amount_vnd: int,
    order_code: str,
) -> str:
    """Build dynamic NAPAS VietQR URL pointing to customer's bank account for Admin refund payout."""
    safe_amount = max(0, int(amount_vnd))
    add_info = f"HOAN TIEN {order_code.strip().upper()}"
    return (
        f"https://img.vietqr.io/image/{quote(bank_id.strip().upper(), safe='')}-"
        f"{quote(account_no.strip(), safe='')}-compact2.png"
        f"?amount={safe_amount}&addInfo={quote(add_info, safe='')}&accountName={quote(account_name.strip().upper(), safe='')}"
    )
