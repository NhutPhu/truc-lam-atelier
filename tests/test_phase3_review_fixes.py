"""Regression tests for all 2 Critical and 8 Important Phase 3 Final Code Review findings."""
from __future__ import annotations

import re
import smtplib
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from backend.auth import optional_customer, require_admin, require_customer

from backend.config import get_settings
from backend.database import Base, get_db
from backend.main import app
from backend.models import Order
from backend.routers import customer_auth as customer_auth_router
from backend.routers import orders as orders_router
from backend.routers import payments as payments_router
from backend.seed import seed_database
from backend.services.mailer import send_order_email
from backend.services.vnpay import (
    build_signed_return_callback_url,
    build_simulator_url,
    verify_simulator_token,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def client_and_session(tmp_path, monkeypatch):
    db_path = tmp_path / "phase3_fixes.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    with TestingSessionLocal() as db:
        seed_database(db)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    monkeypatch.setenv("VNP_TMN_CODE", "")
    monkeypatch.setenv("VNP_HASH_SECRET", "")
    monkeypatch.setenv("BREVO_API_KEY", "")
    monkeypatch.setenv("SMTP_USER", "")
    monkeypatch.setenv("SMTP_PASSWORD", "")
    get_settings.cache_clear()

    customer_auth_router.auth_rate_limiter._hits.clear()
    orders_router.order_rate_limiter._hits.clear()
    if hasattr(payments_router, "retry_rate_limiter"):
        payments_router.retry_rate_limiter._hits.clear()

    with TestClient(app) as c:
        yield c, TestingSessionLocal

    app.dependency_overrides.clear()
    get_settings.cache_clear()


def test_c1_my_orders_does_not_leak_guest_orders_by_email(client_and_session):
    client, _ = client_and_session
    # Seeded guest order TL-2026-1001 belongs to minh.kts@mocanh.vn (user_id=None)
    r = client.post(
        "/api/auth/register",
        json={
            "full_name": "Attacker",
            "email": "minh.kts@mocanh.vn",
            "phone": "0912345678",
            "password": "password123",
        },
    )
    assert r.status_code == 201
    token = r.json()["token"]
    my_orders = client.get("/api/auth/my-orders", headers={"Authorization": f"Bearer {token}"})
    assert my_orders.status_code == 200
    codes = [o["order_code"] for o in my_orders.json()["orders"]]
    assert "TL-2026-1001" not in codes
    assert codes == []


def test_c2_non_ascii_bearer_token_returns_401_and_public_order_does_not_500(client_and_session):
    for bad_token in ["café.abc", "abc.café", "ééé.ààà"]:
        auth_header = f"Bearer {bad_token}"
        with pytest.raises(HTTPException) as exc_c:
            require_customer(auth_header)
        assert exc_c.value.status_code == 401

        with pytest.raises(HTTPException) as exc_a:
            require_admin(auth_header)
        assert exc_a.value.status_code == 401

        # Public optional_customer must return None (never crash 500)
        assert optional_customer(auth_header) is None


def test_i1_register_integrity_error_returns_400_not_500(client_and_session, monkeypatch):
    client, _ = client_and_session
    from sqlalchemy.orm import Session as SASession

    def boom(self):
        raise IntegrityError("INSERT INTO users", {}, Exception("UNIQUE constraint failed: users.email"))

    monkeypatch.setattr(SASession, "commit", boom)
    r = client.post(
        "/api/auth/register",
        json={
            "full_name": "Race User",
            "email": "race@example.com",
            "phone": "0912345678",
            "password": "password123",
        },
    )
    assert r.status_code == 400


def test_i2_retry_is_rate_limited_and_atomic(client_and_session):
    client, _ = client_and_session
    assert hasattr(payments_router, "retry_rate_limiter")
    created = client.post(
        "/api/orders",
        json={
            "customer_name": "Retry User",
            "customer_phone": "0912345678",
            "customer_email": "retry@example.com",
            "city": "TP.HCM",
            "address": "10 Lê Lợi",
            "shipping_method": "standard",
            "payment_method": "vnpay",
            "items": [{"product_id": "den-van-may", "qty": 1}],
        },
    )
    code = created.json()["order_code"]
    statuses = [client.post(f"/api/payments/vnpay/retry/{code}").status_code for _ in range(15)]
    assert 429 in statuses


def test_i3_partial_vnpay_env_disables_simulator_and_isolates_secret(client_and_session, monkeypatch):
    client, _ = client_and_session
    monkeypatch.setenv("VNP_TMN_CODE", "")
    monkeypatch.setenv("VNP_HASH_SECRET", "REAL_PRODUCTION_SECRET_DO_NOT_LEAK")
    get_settings.cache_clear()

    from backend.services.vnpay import is_simulator_enabled

    assert is_simulator_enabled() is False
    r = client.post(
        "/api/payments/simulator/complete",
        json={
            "order_code": "TL-2026-1003",
            "txn_ref": "TL-2026-1003_123456ABCD",
            "amount": 1450000,
            "sig": "a" * 64,
            "outcome": "success",
        },
    )
    assert r.status_code == 403

    # Verify simulator token uses SECRET_KEY, never VNP_HASH_SECRET
    sim_url = build_simulator_url("http://127.0.0.1:8000", "TL-2026-9999", "TL-2026-9999_111111AA", 500000)
    sig = re.search(r"sig=([a-f0-9]+)", sim_url).group(1)
    assert verify_simulator_token("TL-2026-9999", "TL-2026-9999_111111AA", 500000, sig) is True
    monkeypatch.setenv("VNP_HASH_SECRET", "DIFFERENT_SECRET")
    get_settings.cache_clear()
    assert verify_simulator_token("TL-2026-9999", "TL-2026-9999_111111AA", 500000, sig) is True


def test_i4_smtp_from_header_is_valid_rfc2047(monkeypatch):
    monkeypatch.setenv("BREVO_API_KEY", "")
    monkeypatch.setenv("SMTP_USER", "shop@truclam.vn")
    monkeypatch.setenv("SMTP_PASSWORD", "app-password-16ch")
    monkeypatch.setenv("MAIL_FROM_EMAIL", "shop@truclam.vn")
    monkeypatch.setenv("MAIL_FROM_NAME", "TRÚC LÂM Atelier")
    get_settings.cache_clear()

    captured = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=10):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def login(self, u, p):
            pass

        def sendmail(self, frm, to, raw_msg):
            captured["raw"] = raw_msg

    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTP)
    order = {
        "order_code": "TL-2026-7777",
        "customer_name": "Khách Test",
        "customer_email": "khach@example.com",
        "customer_phone": "0912345678",
        "city": "Hà Nội",
        "address": "12 Phố Huế",
        "payment_method": "cod",
        "payment_status": "unpaid",
        "subtotal": 1000000,
        "shipping_fee": 45000,
        "discount": 0,
        "total": 1045000,
        "items_json": [{"name": "Đèn", "qty": 1, "unit_price": 1000000}],
    }
    res = send_order_email(order, "https://truclam.example.com")
    assert res["status"] == "sent"
    from_line = [ln for ln in captured["raw"].splitlines() if ln.startswith("From:")][0]
    assert "<shop@truclam.vn>" in from_line
    get_settings.cache_clear()


def test_i5_order_create_rejects_invalid_email_and_crlf(client_and_session):
    client, _ = client_and_session
    for bad_email in ["not-an-email", "a@b.com\r\nBcc:evil@x.com", "bad email@test.com"]:
        r = client.post(
            "/api/orders",
            json={
                "customer_name": "Khách",
                "customer_phone": "0912345678",
                "customer_email": bad_email,
                "city": "Hà Nội",
                "address": "12 Phố Huế",
                "shipping_method": "standard",
                "payment_method": "cod",
                "items": [{"product_id": "den-van-may", "qty": 1}],
            },
        )
        assert r.status_code == 422


def test_i6_simulator_complete_returns_relative_redirect_url(client_and_session):
    client, _ = client_and_session
    created = client.post(
        "/api/orders",
        json={
            "customer_name": "Sim User",
            "customer_phone": "0912345678",
            "customer_email": "sim@example.com",
            "city": "TP.HCM",
            "address": "12 Lê Lợi",
            "shipping_method": "standard",
            "payment_method": "vnpay",
            "items": [{"product_id": "den-van-may", "qty": 1}],
        },
    ).json()
    qs = parse_qs(urlparse(created["payment_url"]).query)
    sig = qs["sig"][0]
    txn_ref = qs["txn_ref"][0]
    r = client.post(
        "/api/payments/simulator/complete",
        headers={"Host": "evil.attacker.com"},
        json={
            "order_code": created["order_code"],
            "txn_ref": txn_ref,
            "amount": created["totals"]["total"],
            "sig": sig,
            "outcome": "success",
        },
    )
    assert r.status_code == 200
    assert r.json()["redirect_url"].startswith("/api/payments/vnpay/return?")
    assert "evil.attacker.com" not in r.json()["redirect_url"]


def test_i7_stale_failed_callback_cannot_revert_retried_order(client_and_session):
    client, SessionLocal = client_and_session
    created = client.post(
        "/api/orders",
        json={
            "customer_name": "Stale Callback",
            "customer_phone": "0912345678",
            "customer_email": "stale@example.com",
            "city": "Hà Nội",
            "address": "22 Kim Mã",
            "shipping_method": "standard",
            "payment_method": "vnpay",
            "items": [{"product_id": "den-van-may", "qty": 1}],
        },
    ).json()
    code = created["order_code"]
    txn_ref_1 = parse_qs(urlparse(created["payment_url"]).query)["txn_ref"][0]
    total = created["totals"]["total"]

    # Retry generates txn_ref_2 and keeps payment_status='pending_online'
    retried = client.post(f"/api/payments/vnpay/retry/{code}").json()
    assert retried["vnp_txn_ref"] != txn_ref_1

    # Replaying a signed failed callback for old txn_ref_1 must NOT flip retried order to failed
    stale_fail_url = build_signed_return_callback_url(
        base_url="",
        txn_ref=txn_ref_1,
        amount_vnd=total,
        response_code="24",
    )
    query = stale_fail_url.split("?", 1)[1]
    ipn = client.get(f"/api/payments/vnpay/ipn?{query}")
    assert ipn.status_code == 200

    with SessionLocal() as db:
        order = db.get(Order, code)
        assert order.payment_status == "pending_online"


def test_i8_payment_result_js_trusts_server_order_status_not_query_params():
    js = (PROJECT_ROOT / "js" / "payment-result.js").read_text(encoding="utf-8")
    assert "status === 'paid' ||" not in js
    assert "order && order.payment_status === 'paid'" in js
    assert "params.get('msg')" not in js

    sandbox_html = (PROJECT_ROOT / "payment-sandbox.html").read_text(encoding="utf-8")
    assert "startsWith('/')" in sandbox_html
