"""Tests for Task 2: VNPay 2.1.0 HMAC-SHA512 signing/verification, Dynamic VietQR, and Dual 0-VND HTML Mailer."""
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlparse

from backend.config import Settings
from backend.services.mailer import render_order_email_html, send_order_email
from backend.services.vietqr import build_vietqr_info
from backend.services.vnpay import (
    build_vnpay_payment_url,
    extract_order_code,
    make_txn_ref,
    verify_vnpay_signature,
)


def _sample_order_dict(payment_method="bank", payment_status="unpaid"):
    return {
        "order_code": "TL-2026-5555",
        "customer_name": "Nguyễn <script>An</script>",
        "customer_phone": "0908123456",
        "customer_email": "khach@example.com",
        "city": "TP. Hồ Chí Minh",
        "address": "48 Xuân Thủy, Thảo Điền",
        "shipping_method": "crate",
        "payment_method": payment_method,
        "payment_status": payment_status,
        "payment_ref": "VNP998877" if payment_status == "paid" else None,
        "voucher_code": "TRUCLAM10",
        "subtotal": 4200000,
        "discount": 420000,
        "standard_fee": 0,
        "crate_fee": 120000,
        "total": 3900000,
        "items": [
            {
                "name": 'Đèn Thả Trần Xoắn Ốc "Vân Mây"',
                "size_label": "Tiêu chuẩn (Ø 68cm)",
                "finish_name": "Tre hun mật ong",
                "unit_price": 4200000,
                "qty": 1,
            }
        ],
    }


def test_vnpay_210_signing_and_tamper_rejection():
    secret = "TESTSECRETKEY1234567890"
    txn_ref = make_txn_ref("TL-2026-5555")
    assert txn_ref.startswith("TL-2026-5555_")
    assert extract_order_code(txn_ref) == "TL-2026-5555"

    url = build_vnpay_payment_url(
        order_code="TL-2026-5555",
        txn_ref=txn_ref,
        amount_vnd=3900000,
        client_ip="127.0.0.1",
        return_url="https://truc-lam.onrender.com/api/payments/vnpay/return",
        tmn_code="DEMO1234",
        hash_secret=secret,
        payment_url="https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
    )
    parsed = urlparse(url)
    qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    assert qs["vnp_Version"] == "2.1.0"
    assert qs["vnp_Amount"] == "390000000"
    assert qs["vnp_TxnRef"] == txn_ref
    assert verify_vnpay_signature(qs, secret) is True

    # Tampered amount must fail HMAC-SHA512 check
    tampered = dict(qs)
    tampered["vnp_Amount"] = "100"
    assert verify_vnpay_signature(tampered, secret) is False


def test_dynamic_vietqr_url_contains_exact_amount_and_code():
    info = build_vietqr_info("TL-2026-5555", 3900000)
    assert "img.vietqr.io/image/" in info["qr_url"]
    assert "amount=3900000" in info["qr_url"]
    assert "addInfo=TL-2026-5555" in info["qr_url"]


def test_email_html_rendering_escapes_xss_and_embeds_vietqr_only_when_unpaid_bank():
    order_bank = _sample_order_dict("bank", "unpaid")
    subject, text_body, html_body = render_order_email_html(order_bank, "https://truc-lam.onrender.com", "order_created")
    assert "TL-2026-5555" in subject
    assert "<script>" not in html_body
    assert "&lt;script&gt;" in html_body
    assert "3.900.000₫" in html_body
    assert "https://truc-lam.onrender.com/track.html?code=TL-2026-5555" in html_body
    assert "img.vietqr.io" in html_body
    assert "TL-2026-5555" in text_body

    # Paid order omits VietQR block
    order_paid = _sample_order_dict("bank", "paid")
    _, _, html_paid = render_order_email_html(order_paid, "https://truc-lam.onrender.com", "payment_confirmed")
    assert "img.vietqr.io" not in html_paid
    assert "Đã thanh toán" in html_paid


def test_send_order_email_brevo_smtp_skipped_and_error_isolation():
    order = _sample_order_dict("cod", "unpaid")
    base_kwargs = dict(
        DATABASE_URL="sqlite:///./x.db",
        ADMIN_PASSWORD="x",
        SECRET_KEY="x",
        PUBLIC_BASE_URL="https://demo.onrender.com",
        LLM_PROVIDER="auto",
        OLLAMA_BASE_URL="",
        OLLAMA_CHAT_MODEL="qwen2.5:7b",
        OLLAMA_EMBED_MODEL="bge-m3",
        GROQ_API_KEY="",
        GROQ_MODEL="llama",
        VNP_TMN_CODE="",
        VNP_HASH_SECRET="",
        VNP_PAYMENT_URL="https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
        VIETQR_BANK_ID="VCB",
        VIETQR_ACCOUNT_NO="00110068241988",
        VIETQR_ACCOUNT_NAME="TRUC LAM ATELIER",
        VIETQR_TEMPLATE="compact2",
        BREVO_API_KEY="",
        MAIL_FROM_EMAIL="",
        MAIL_FROM_NAME="TRÚC LÂM Atelier",
        SMTP_HOST="smtp.gmail.com",
        SMTP_PORT=465,
        SMTP_USER="",
        SMTP_PASSWORD="",
    )

    # 1. Unconfigured -> skipped cleanly
    with patch("backend.services.mailer.get_settings", return_value=Settings(**base_kwargs)):
        r_skip = send_order_email(order, "https://demo.onrender.com")
        assert r_skip["status"] == "skipped"

    # 2. Brevo configured -> posts to Brevo HTTPS API
    brevo_cfg = Settings(**{**base_kwargs, "BREVO_API_KEY": "xkeysib-test", "MAIL_FROM_EMAIL": "shop@truclam.vn"})
    mock_resp = MagicMock(status_code=201)
    mock_resp.raise_for_status.return_value = None
    with patch("backend.services.mailer.get_settings", return_value=brevo_cfg), \
         patch("httpx.Client.post", return_value=mock_resp) as mock_post:
        r_brevo = send_order_email(order, "https://demo.onrender.com")
        assert r_brevo["status"] == "sent"
        assert r_brevo["provider"] == "brevo"
        assert mock_post.called

    # 3. SMTP SSL configured -> sends via smtplib.SMTP_SSL
    smtp_cfg = Settings(**{**base_kwargs, "SMTP_USER": "demo@gmail.com", "SMTP_PASSWORD": "app-password"})
    with patch("backend.services.mailer.get_settings", return_value=smtp_cfg), \
         patch("smtplib.SMTP_SSL") as mock_smtp:
        r_smtp = send_order_email(order, "https://demo.onrender.com")
        assert r_smtp["status"] == "sent"
        assert r_smtp["provider"] == "smtp"
        assert mock_smtp.called

    # 4. Network error -> caught cleanly, returns failed without raising
    with patch("backend.services.mailer.get_settings", return_value=brevo_cfg), \
         patch("httpx.Client.post", side_effect=RuntimeError("network down")):
        r_fail = send_order_email(order, "https://demo.onrender.com")
        assert r_fail["status"] == "failed"
        assert "network down" in r_fail["error"]
