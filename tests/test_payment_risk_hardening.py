"""Tests for real-world payment risk hardening: VNPay expiry/restock, idempotency, late-paid refund alert, auto-sync, 7-day fund split."""
from __future__ import annotations

import pathlib
import re
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import get_settings
from backend.database import Base, get_db
from backend.main import create_app
from backend.models import Order, Product
from backend.routers import admin as admin_router
from backend.routers import catalog as catalog_router
from backend.routers import customer_auth as customer_auth_router
from backend.routers import orders as orders_router
from backend.routers import payments as payments_router
from backend.seed import seed_database
from backend.services.vnpay import build_signed_return_callback_url


@pytest.fixture()
def risk_env(tmp_path, monkeypatch):
    db_file = tmp_path / "payment_risks.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        seed_database(db)

    monkeypatch.setenv("ADMIN_PASSWORD", "truclam2026")
    monkeypatch.setenv("VNP_TMN_CODE", "")
    monkeypatch.setenv("VNP_HASH_SECRET", "")
    get_settings.cache_clear()

    orders_router.order_rate_limiter.reset()
    orders_router.track_rate_limiter.reset()
    orders_router.cancel_rate_limiter.reset()
    payments_router.retry_rate_limiter.reset()
    customer_auth_router.auth_rate_limiter.reset()
    if hasattr(admin_router, "login_rate_limiter"):
        admin_router.login_rate_limiter.reset()
    orders_router._idempotency_cache.clear()
    catalog_router.invalidate_catalog_cache()

    app = create_app(init_lifespan=False)

    def override_get_db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, Session

    get_settings.cache_clear()


def _admin_headers(client: TestClient) -> dict[str, str]:
    tok = client.post("/api/admin/login", json={"username": "admin", "password": "truclam2026"}).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def _order_payload(payment_method: str = "vnpay", qty: int = 2) -> dict:
    return {
        "customer_name": "Trần Gia Huy",
        "customer_phone": "0909888777",
        "customer_email": "huy@example.com",
        "city": "TP. Hồ Chí Minh",
        "address": "25 Điện Biên Phủ, Bình Thạnh",
        "shipping_method": "standard",
        "payment_method": payment_method,
        "items": [{"product_id": "khay-tinh-tam", "size_label": "Tiêu chuẩn (44 × 26cm)", "finish_id": "hun-nau-tram", "qty": qty}],
    }


def test_expired_vnpay_order_auto_cancels_restores_stock_and_blocks_retry(risk_env):
    client, Session = risk_env
    with Session() as db:
        stock_initial = db.get(Product, "khay-tinh-tam").stock

    res = client.post("/api/orders", json=_order_payload("vnpay", qty=2))
    assert res.status_code == 201
    code = res.json()["order_code"]
    assert re.match(r"^TL-2026-[A-Z0-9]{6}$", code)

    with Session() as db:
        assert db.get(Product, "khay-tinh-tam").stock == stock_initial - 2
        order = db.get(Order, code)
        # Strict 10-minute VNPay expiry (11 minutes ago must expire immediately)
        order.created_at = datetime.now(timezone.utc) - timedelta(minutes=11)
        db.commit()

    # Tracking (or catalog/admin) automatically releases expired VNPay stock and returns 404 (order not created)
    tracked = client.get("/api/orders/track", params={"code": code})
    assert tracked.status_code == 404

    with Session() as db:
        o = db.get(Order, code)
        assert o.status == "cancelled"
        assert o.payment_status == "failed"
        assert "10 phút" in (o.cancel_reason or "")
        assert db.get(Product, "khay-tinh-tam").stock == stock_initial

    # Unpaid/expired VNPay draft is hidden from Admin orders list and retry is blocked
    admin_hdr = _admin_headers(client)
    admin_codes = [x["order_code"] for x in client.get("/api/admin/orders", headers=admin_hdr).json()["orders"]]
    assert code not in admin_codes
    assert client.post(f"/api/payments/vnpay/retry/{code}").status_code == 400


def test_order_idempotency_key_prevents_duplicate_orders_and_double_stock_deduction(risk_env):
    client, Session = risk_env
    with Session() as db:
        stock_initial = db.get(Product, "khay-tinh-tam").stock

    headers = {"X-Idempotency-Key": "nt-checkout-key-001"}
    with patch("backend.routers.orders.dispatch_order_email_task") as mock_mail:
        r1 = client.post("/api/orders", json=_order_payload("cod", qty=2), headers=headers)
        r2 = client.post("/api/orders", json=_order_payload("cod", qty=2), headers=headers)

    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["order_code"] == r2.json()["order_code"]
    assert mock_mail.call_count == 1
    with Session() as db:
        assert db.get(Product, "khay-tinh-tam").stock == stock_initial - 2


def test_late_vnpay_success_after_cancel_flags_refund_pending_and_alerts_email(risk_env):
    client, Session = risk_env
    admin_hdr = _admin_headers(client)

    res = client.post("/api/orders", json=_order_payload("vnpay", qty=1))
    code = res.json()["order_code"]
    with Session() as db:
        order = db.get(Order, code)
        txn_ref = order.vnp_txn_ref
        total = order.total

    # Order is cancelled before VNPay callback arrives
    assert client.patch(f"/api/admin/orders/{code}", json={"status": "cancelled"}, headers=admin_hdr).status_code == 200

    # Late 00 IPN arrives after bank actually debited customer
    ok_url = build_signed_return_callback_url("http://testserver", txn_ref, total, "00", transaction_no="VNP-LATE-999")
    ok_qs = {k: v[0] for k, v in parse_qs(urlparse(ok_url).query).items()}
    with patch("backend.routers.payments.dispatch_order_email_task") as mock_mail:
        ipn = client.get("/api/payments/vnpay/ipn", params=ok_qs)
        assert ipn.status_code == 200
        assert ipn.json()["RspCode"] == "02"
        assert mock_mail.call_count == 1

    with Session() as db:
        o = db.get(Order, code)
        assert o.status == "cancelled"
        assert o.payment_status == "refund_pending"
        assert o.refund_status == "pending"
        assert o.payment_ref == "VNP-LATE-999"
        assert o.refund_amount == total


def test_retry_rejects_mismatched_authenticated_user(risk_env):
    client, _ = risk_env
    u1 = client.post(
        "/api/auth/register",
        json={"full_name": "Chủ Đơn", "email": "owner1@example.com", "phone": "0901112222", "password": "password123"},
    ).json()["token"]
    u2 = client.post(
        "/api/auth/register",
        json={"full_name": "Người Khác", "email": "other2@example.com", "phone": "0903334444", "password": "password123"},
    ).json()["token"]

    order = client.post(
        "/api/orders",
        json=_order_payload("vnpay", qty=1),
        headers={"Authorization": f"Bearer {u1}"},
    )
    code = order.json()["order_code"]

    # Another logged-in user cannot hijack retry
    bad = client.post(f"/api/payments/vnpay/retry/{code}", headers={"Authorization": f"Bearer {u2}"})
    assert bad.status_code == 403

    # Owner can retry cleanly
    ok = client.post(f"/api/payments/vnpay/retry/{code}", headers={"Authorization": f"Bearer {u1}"})
    assert ok.status_code == 200


def test_vietqr_paid_auto_crafting_and_cod_completed_auto_paid_and_7day_fund_split(risk_env):
    client, Session = risk_env
    admin_hdr = _admin_headers(client)

    # 1. VietQR paid automatically advances pending -> crafting
    bank_order = client.post("/api/orders", json=_order_payload("bank", qty=1)).json()
    bank_code = bank_order["order_code"]
    client.patch(
        f"/api/admin/orders/{bank_code}/payment",
        json={"payment_status": "paid", "send_email": False},
        headers=admin_hdr,
    )
    with Session() as db:
        bo = db.get(Order, bank_code)
        assert bo.payment_status == "paid"
        assert bo.status == "crafting"

    # 2. COD completed automatically marks paid (COD-COLLECTED)
    cod_order = client.post("/api/orders", json=_order_payload("cod", qty=1)).json()
    cod_code = cod_order["order_code"]
    client.patch(f"/api/admin/orders/{cod_code}", json={"status": "completed"}, headers=admin_hdr)
    with Session() as db:
        co = db.get(Order, cod_code)
        assert co.status == "completed"
        assert co.payment_status == "paid"
        assert co.payment_ref == "COD-COLLECTED"

    # 3. 7-day fund split separates recent completed orders from >7-day disbursable orders
    with Session() as db:
        co = db.get(Order, cod_code)
        co.completed_at = datetime.now(timezone.utc) - timedelta(days=9)
        db.commit()

    fund = client.get("/api/fund-summary").json()
    assert fund["disbursable_orders_count"] >= 1
    assert fund["fund_2pct_disbursable"] >= int(round(cod_order["totals"]["total"] * 0.02))
    stages = {row["order_code"]: row["fund_stage"] for row in fund["eligible_orders"]}
    assert stages.get(cod_code) == "disbursable"


def test_checkout_js_does_not_clear_cart_before_vnpay_redirect():
    src = pathlib.Path("js/checkout.js").read_text(encoding="utf-8")
    m = re.search(r"if\s*\(apiRes\.payment_url\)\s*\{([\s\S]*?)\}", src)
    assert m, "Could not locate apiRes.payment_url redirect block in js/checkout.js"
    assert "Store.clearCart()" not in m.group(1)


def test_vietqr_1hour_expiry_restores_stock_and_email_includes_exact_timestamps(risk_env):
    from backend.services.mailer import order_to_email_dict, render_order_email_html

    client, Session = risk_env
    with Session() as db:
        stock_initial = db.get(Product, "khay-tinh-tam").stock

    with patch("backend.routers.orders.dispatch_order_email_task"):
        res = client.post("/api/orders", json=_order_payload("bank", qty=2))
    assert res.status_code == 201
    body = res.json()
    code = body["order_code"]
    assert body["payment_expires_at"] is not None

    created_dt = datetime.fromisoformat(body["created_at"])
    expires_dt = datetime.fromisoformat(body["payment_expires_at"])
    assert abs((expires_dt - created_dt).total_seconds() - 3600) < 2

    # Track response exposes live payment_expires_at before expiry
    tr_active = client.get("/api/orders/track", params={"code": code})
    assert tr_active.status_code == 200
    assert tr_active.json()["payment_expires_at"] == body["payment_expires_at"]

    # Email HTML & text include exact HH:MM:SS placement time and +1h auto-cancel time in GMT+7
    with Session() as db:
        order_obj = db.get(Order, code)
        order_obj.created_at = datetime(2026, 12, 24, 14, 30, 15, tzinfo=timezone.utc)  # 21:30:15 GMT+7
        db.commit()
        _, txt_body, html_body = render_order_email_html(
            order_to_email_dict(order_obj),
            "https://truc-lam-atelier.onrender.com",
            event_type="order_created",
            db=db,
        )
    assert "21:30:15 ngày 24/12/2026 (GMT+7)" in html_body
    assert "22:30:15 ngày 24/12/2026 (GMT+7)" in html_body
    assert "21:30:15 ngày 24/12/2026 (GMT+7)" in txt_body
    assert "22:30:15 ngày 24/12/2026 (GMT+7)" in txt_body

    # Simulate order older than 60 minutes -> tracking auto-cancels and restores stock
    with Session() as db:
        o = db.get(Order, code)
        o.created_at = datetime.now(timezone.utc) - timedelta(minutes=65)
        db.commit()

    tr_expired = client.get("/api/orders/track", params={"code": code})
    assert tr_expired.status_code == 200
    assert tr_expired.json()["status"] == "cancelled"
    assert tr_expired.json()["payment_status"] == "failed"
    assert tr_expired.json()["payment_expires_at"] is None
    assert "1 giờ" in (tr_expired.json()["cancel_reason"] or "")

    with Session() as db:
        assert db.get(Product, "khay-tinh-tam").stock == stock_initial


def test_vnpay_10min_strict_blocks_confirm_transfer_and_vietqr_confirm_transfer_pauses_1h_timer(risk_env):
    client, Session = risk_env
    admin_hdr = _admin_headers(client)

    # 1. VNPay order has 10-minute expiry and STRICTLY forbids manual confirm-transfer (400)
    vnp_res = client.post("/api/orders", json=_order_payload("vnpay", qty=1))
    assert vnp_res.status_code == 201
    vnp_body = vnp_res.json()
    vnp_code = vnp_body["order_code"]
    vnp_created = datetime.fromisoformat(vnp_body["created_at"])
    vnp_expires = datetime.fromisoformat(vnp_body["payment_expires_at"])
    assert abs((vnp_expires - vnp_created).total_seconds() - 600) < 2

    bad_transfer = client.post(
        f"/api/orders/{vnp_code}/confirm-transfer",
        json={"customer_phone": "0909888777", "transfer_ref": "FAKE123"},
    )
    assert bad_transfer.status_code == 400

    tr_vnp = client.get("/api/orders/track", params={"code": vnp_code}).json()
    assert tr_vnp["can_confirm_transfer"] is False

    # 2. VietQR order allows owner-verified confirm-transfer -> verifying, pauses 1h auto-cancel
    with patch("backend.routers.orders.dispatch_order_email_task"):
        bank_res = client.post("/api/orders", json=_order_payload("bank", qty=1))
    bank_code = bank_res.json()["order_code"]

    # Wrong phone rejected (403)
    assert client.post(
        f"/api/orders/{bank_code}/confirm-transfer",
        json={"customer_phone": "0999000111"},
    ).status_code == 403

    # Correct phone pauses 1-hour expiry and moves to verifying
    ok_tr = client.post(
        f"/api/orders/{bank_code}/confirm-transfer",
        json={"customer_phone": "0909888777", "transfer_ref": "FT263589900"},
    )
    assert ok_tr.status_code == 200
    assert ok_tr.json()["payment_status"] == "verifying"
    assert "FT263589900" in (ok_tr.json()["payment_ref"] or "")

    # Simulate 90 minutes passing (past 1h unpaid limit, still under 24h verifying limit) -> MUST NOT auto-cancel!
    with Session() as db:
        bo = db.get(Order, bank_code)
        bo.created_at = datetime.now(timezone.utc) - timedelta(minutes=90)
        db.commit()

    tr_bank = client.get("/api/orders/track", params={"code": bank_code}).json()
    assert tr_bank["status"] == "pending"
    assert tr_bank["payment_status"] == "verifying"
    assert tr_bank["payment_expires_at"] is None
    assert tr_bank["can_confirm_transfer"] is False

    # Admin verifies bank statement and confirms paid -> moves to crafting cleanly!
    paid_r = client.patch(
        f"/api/admin/orders/{bank_code}/payment",
        json={"payment_status": "paid", "send_email": False},
        headers=admin_hdr,
    )
    assert paid_r.status_code == 200
    with Session() as db:
        bo = db.get(Order, bank_code)
        assert bo.payment_status == "paid"
        assert bo.status == "crafting"


def test_admin_orders_prioritize_payment_verification_fifo_oldest_first(risk_env):
    client, Session = risk_env
    admin_hdr = _admin_headers(client)

    with patch("backend.routers.orders.dispatch_order_email_task"):
        o_v1 = client.post("/api/orders", json=_order_payload("bank", qty=1)).json()["order_code"]
        o_v2 = client.post("/api/orders", json=_order_payload("bank", qty=1)).json()["order_code"]
        o_u1 = client.post("/api/orders", json=_order_payload("bank", qty=1)).json()["order_code"]
        o_u2 = client.post("/api/orders", json=_order_payload("bank", qty=1)).json()["order_code"]
        o_cod = client.post("/api/orders", json=_order_payload("cod", qty=1)).json()["order_code"]

    # Mark o_v1 and o_v2 as customer-confirmed transfer (verifying)
    assert client.post(f"/api/orders/{o_v1}/confirm-transfer", json={"customer_phone": "0909888777"}).status_code == 200
    assert client.post(f"/api/orders/{o_v2}/confirm-transfer", json={"customer_phone": "0909888777"}).status_code == 200

    # Set explicit timestamps so FIFO ordering is deterministic
    now = datetime.now(timezone.utc)
    with Session() as db:
        db.get(Order, o_v1).created_at = now - timedelta(minutes=30)  # oldest verifying -> MUST be #1
        db.get(Order, o_v2).created_at = now - timedelta(minutes=10)  # newer verifying -> MUST be #2
        db.get(Order, o_u1).created_at = now - timedelta(minutes=25)  # oldest unpaid VietQR -> MUST be #3
        db.get(Order, o_u2).created_at = now - timedelta(minutes=5)   # newer unpaid VietQR -> MUST be #4
        db.get(Order, o_cod).created_at = now - timedelta(minutes=1)  # newest COD -> comes AFTER all VietQR pending
        db.commit()

    all_orders = client.get("/api/admin/orders?status=all", headers=admin_hdr).json()["orders"]
    all_codes = [o["order_code"] for o in all_orders]
    assert all_codes[:5] == [o_v1, o_v2, o_u1, o_u2, o_cod]

    verify_only = client.get("/api/admin/orders?status=verify_payment", headers=admin_hdr).json()["orders"]
    assert [o["order_code"] for o in verify_only] == [o_v1, o_v2, o_u1, o_u2]


