"""TDD tests for Customer Order Cancellation, 7-Day Refund Requests, and Admin Refund Approval."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from backend.config import get_settings
from backend.database import Base, ensure_order_columns, get_db
from backend.main import app
from backend.models import Order, Product
from backend.routers import admin as admin_router
from backend.routers import customer_auth as customer_auth_router
from backend.routers import orders as orders_router
from backend.seed import seed_database


@pytest.fixture()
def refund_env(tmp_path, monkeypatch):
    db_path = tmp_path / "cancel_refund.db"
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
    monkeypatch.setenv("ADMIN_PASSWORD", "truclam2026")
    monkeypatch.setenv("BREVO_API_KEY", "")
    monkeypatch.setenv("SMTP_USER", "")
    monkeypatch.setenv("SMTP_PASSWORD", "")
    get_settings.cache_clear()

    if hasattr(admin_router, "login_rate_limiter"):
        admin_router.login_rate_limiter._hits.clear()
    customer_auth_router.auth_rate_limiter._hits.clear()
    orders_router.order_rate_limiter._hits.clear()
    orders_router.track_rate_limiter._hits.clear()
    if hasattr(orders_router, "cancel_rate_limiter"):
        orders_router.cancel_rate_limiter._hits.clear()

    with TestClient(app) as c:
        yield c, TestingSessionLocal

    app.dependency_overrides.clear()
    get_settings.cache_clear()


def _admin_headers(client: TestClient) -> dict[str, str]:
    tok = client.post("/api/admin/login", json={"username": "admin", "password": "truclam2026"}).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def _register_and_login(client: TestClient, email: str = "cancel.test@example.com") -> str:
    r = client.post(
        "/api/auth/register",
        json={
            "full_name": "Nguyễn Thảo My",
            "email": email,
            "phone": "0912345678",
            "password": "password123",
        },
    )
    assert r.status_code == 201
    return r.json()["token"]


def _create_order(client: TestClient, payment_method: str = "cod", token: str | None = None, qty: int = 2) -> dict:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    r = client.post(
        "/api/orders",
        headers=headers,
        json={
            "customer_name": "Nguyễn Thảo My",
            "customer_phone": "0912345678",
            "customer_email": "cancel.test@example.com",
            "city": "TP. Hồ Chí Minh",
            "address": "15 Võ Văn Ngân, Thủ Đức",
            "shipping_method": "standard",
            "payment_method": payment_method,
            "items": [{"product_id": "khay-tinh-tam", "qty": qty}],
        },
    )
    assert r.status_code == 201
    return r.json()


def test_ensure_order_columns_adds_cancel_and_refund_columns_safely(tmp_path):
    legacy_db = tmp_path / "legacy_orders.db"
    eng = create_engine(f"sqlite:///{legacy_db}", connect_args={"check_same_thread": False})
    with eng.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE orders (
                    order_code VARCHAR(32) PRIMARY KEY,
                    customer_name VARCHAR(160) NOT NULL,
                    total INTEGER NOT NULL,
                    status VARCHAR(24) NOT NULL DEFAULT 'pending'
                )
                """
            )
        )
        conn.execute(text("INSERT INTO orders VALUES ('TL-2026-0001', 'Khách Cũ', 1450000, 'pending')"))

    ensure_order_columns(eng)

    with eng.connect() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(orders)")).fetchall()}
        expected = {
            "cancel_reason",
            "cancelled_at",
            "completed_at",
            "refund_status",
            "refund_amount",
            "refund_reason",
            "refund_bank_info",
            "refund_ref",
            "refund_note",
            "refunded_at",
        }
        assert expected.issubset(cols)
        preserved = conn.execute(text("SELECT order_code, refund_status FROM orders WHERE order_code='TL-2026-0001'")).fetchone()
        assert preserved == ("TL-2026-0001", "none")


def test_guest_cancel_unpaid_order_verifies_phone_restores_stock_and_blocks_shipping(refund_env):
    client, SessionLocal = refund_env
    with SessionLocal() as db:
        stock_before = db.get(Product, "khay-tinh-tam").stock

    order = _create_order(client, payment_method="cod", qty=2)
    code = order["order_code"]

    with SessionLocal() as db:
        assert db.get(Product, "khay-tinh-tam").stock == stock_before - 2

    # Wrong phone must be rejected (403)
    bad = client.post(
        f"/api/orders/{code}/cancel",
        json={"reason": "Đổi ý không mua nữa", "customer_phone": "0999999999"},
    )
    assert bad.status_code == 403

    # Correct phone cancels order and restores stock atomically
    with patch("backend.routers.orders.dispatch_order_email_task") as mock_mail:
        ok = client.post(
            f"/api/orders/{code}/cancel",
            json={"reason": "Nhập nhầm địa chỉ giao hàng", "customer_phone": "0912 345 678"},
        )
        assert ok.status_code == 200
        body = ok.json()
        assert body["status"] == "cancelled"
        assert body["payment_status"] == "unpaid"
        assert body["refund_status"] == "none"
        assert body["cancel_reason"] == "Nhập nhầm địa chỉ giao hàng"
        assert mock_mail.called

    with SessionLocal() as db:
        assert db.get(Product, "khay-tinh-tam").stock == stock_before

    # Second cancel must fail (400) and NOT double-restore stock
    dup = client.post(
        f"/api/orders/{code}/cancel",
        json={"reason": "Hủy lại lần 2", "customer_phone": "0912345678"},
    )
    assert dup.status_code == 400
    with SessionLocal() as db:
        assert db.get(Product, "khay-tinh-tam").stock == stock_before


def test_paid_order_cancel_requires_bank_info_and_admin_approves_refund(refund_env):
    client, SessionLocal = refund_env
    user_tok = _register_and_login(client)
    admin_hdr = _admin_headers(client)

    order = _create_order(client, payment_method="bank", token=user_tok, qty=1)
    code = order["order_code"]

    # Admin confirms payment first
    pay = client.patch(
        f"/api/admin/orders/{code}/payment",
        headers=admin_hdr,
        json={"payment_status": "paid", "send_email": False},
    )
    assert pay.status_code == 200

    # Cancelling a PAID order without refund_bank_info must fail (400)
    no_bank = client.post(
        f"/api/orders/{code}/cancel",
        headers={"Authorization": f"Bearer {user_tok}"},
        json={"reason": "Đổi sang sản phẩm khác"},
    )
    assert no_bank.status_code == 400

    # Cancelling with valid bank info transitions to cancelled + refund_pending
    cancel_r = client.post(
        f"/api/orders/{code}/cancel",
        headers={"Authorization": f"Bearer {user_tok}"},
        json={
            "reason": "Đổi sang sản phẩm khác",
            "refund_bank_info": {
                "bank_id": "MB",
                "account_no": "0987654321",
                "account_name": "NGUYEN THAO MY",
            },
        },
    )
    assert cancel_r.status_code == 200
    cdata = cancel_r.json()
    assert cdata["status"] == "cancelled"
    assert cdata["payment_status"] == "refund_pending"
    assert cdata["refund_status"] == "pending"
    assert cdata["refund_amount"] == order["totals"]["total"]

    # Admin sees refund QR URL and pending_refunds count in stats
    orders_admin = client.get("/api/admin/orders?status=refund_queue", headers=admin_hdr).json()["orders"]
    matched = [o for o in orders_admin if o["order_code"] == code]
    assert len(matched) == 1
    assert "img.vietqr.io/image/MB-0987654321" in matched[0]["refund_qr_url"]

    stats_before = client.get("/api/admin/stats", headers=admin_hdr).json()
    assert stats_before["pending_refunds"] >= 1

    # Admin cannot reject a refund for a paid order already cancelled before shipping
    bad_rej = client.post(
        f"/api/admin/orders/{code}/refund",
        headers=admin_hdr,
        json={"action": "reject", "refund_note": "Không đồng ý"},
    )
    assert bad_rej.status_code == 400

    # Admin approves refund with bank transfer reference
    approve = client.post(
        f"/api/admin/orders/{code}/refund",
        headers=admin_hdr,
        json={
            "action": "approve",
            "refund_ref": "FT2635899911",
            "refund_note": "Đã chuyển hoàn qua MBBank",
        },
    )
    assert approve.status_code == 200
    adata = approve.json()
    assert adata["payment_status"] == "refunded"
    assert adata["refund_status"] == "refunded"
    assert adata["refund_ref"] == "FT2635899911"


def test_completed_order_7day_refund_request_reject_and_expired_window(refund_env):
    client, SessionLocal = refund_env
    user_tok = _register_and_login(client, email="refund7d@example.com")
    other_tok = _register_and_login(client, email="other.user@example.com")
    admin_hdr = _admin_headers(client)

    order = _create_order(client, payment_method="bank", token=user_tok, qty=1)
    code = order["order_code"]

    # Mark paid and completed
    client.patch(f"/api/admin/orders/{code}/payment", headers=admin_hdr, json={"payment_status": "paid", "send_email": False})
    client.patch(f"/api/admin/orders/{code}", headers=admin_hdr, json={"status": "completed"})

    # Another logged-in user cannot request refund for someone else's order (IDOR guard)
    idor = client.post(
        f"/api/orders/{code}/refund-request",
        headers={"Authorization": f"Bearer {other_tok}"},
        json={
            "reason": "Sản phẩm bị móp khi vận chuyển",
            "refund_bank_info": {"bank_id": "VCB", "account_no": "1234567890", "account_name": "ATTACKER"},
        },
    )
    assert idor.status_code == 403

    # Owner submits 7-day refund request
    req = client.post(
        f"/api/orders/{code}/refund-request",
        headers={"Authorization": f"Bearer {user_tok}"},
        json={
            "reason": "Hư hỏng do vận chuyển: gãy 2 nan ở góc khay",
            "refund_bank_info": {"bank_id": "VCB", "account_no": "0011223344", "account_name": "NGUYEN THAO MY"},
        },
    )
    assert req.status_code == 200
    assert req.json()["refund_status"] == "requested"

    # Admin rejects with explanation -> status becomes rejected
    rej = client.post(
        f"/api/admin/orders/{code}/refund",
        headers=admin_hdr,
        json={"action": "reject", "refund_note": "Chưa nhận được ảnh kiểm chứng tình trạng kiện hàng."},
    )
    assert rej.status_code == 200
    assert rej.json()["refund_status"] == "rejected"

    # Simulate order completed 10 days ago (> 7-day return window) -> refund request must be rejected (400)
    with SessionLocal() as db:
        o = db.get(Order, code)
        o.completed_at = datetime.now(timezone.utc) - timedelta(days=10)
        db.commit()

    expired = client.post(
        f"/api/orders/{code}/refund-request",
        headers={"Authorization": f"Bearer {user_tok}"},
        json={
            "reason": "Gửi lại yêu cầu sau 10 ngày",
            "refund_bank_info": {"bank_id": "VCB", "account_no": "0011223344", "account_name": "NGUYEN THAO MY"},
        },
    )
    assert expired.status_code == 400


def test_public_fund_summary_and_policy_page_and_low_price_test_product(refund_env):
    client, _ = refund_env

    # Policy page serves cleanly
    pol = client.get("/policy.html")
    assert pol.status_code == 200
    assert "Quỹ Đồng Hành Nếp Tre" in pol.text

    # Public fund summary computes 2% on eligible completed paid orders with no PII
    fund = client.get("/api/fund-summary")
    assert fund.status_code == 200
    fdata = fund.json()
    assert fdata["rate_percent"] == 2
    assert fdata["eligible_orders_count"] >= 1
    assert fdata["fund_2pct_total"] == int(round(fdata["eligible_revenue"] * 0.02))
    for row in fdata["eligible_orders"]:
        assert "customer_phone" not in row
        assert "customer_email" not in row

    # Cheap test product (25.000 VND) exists and can be ordered under 100.000 VND
    prod = client.get("/api/products/lot-ly-thai-my")
    assert prod.status_code == 200
    assert prod.json()["price"] == 25000

    order = client.post(
        "/api/orders",
        json={
            "customer_name": "Khách Test QR",
            "customer_phone": "0912345678",
            "customer_email": "testqr@example.com",
            "city": "TP. Hồ Chí Minh",
            "address": "12 Võ Văn Ngân",
            "shipping_method": "standard",
            "payment_method": "bank",
            "voucher_code": "FREESHIP",
            "items": [{"product_id": "lot-ly-thai-my", "qty": 1}],
        },
    )
    assert order.status_code == 201
    assert order.json()["totals"]["total"] == 25000
    assert "amount=25000" in order.json()["vietqr"]["qr_url"]
