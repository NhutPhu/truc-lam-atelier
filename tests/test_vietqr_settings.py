"""Tests for dynamic VietQR bank account configuration from Admin dashboard."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.config import get_settings
from backend.database import Base, get_db
from backend.main import app
from backend.routers import admin as admin_router
from backend.routers import orders as orders_router
from backend.seed import seed_database
from backend.services.mailer import render_order_email_html


@pytest.fixture()
def client_and_session(tmp_path, monkeypatch):
    db_path = tmp_path / "vietqr_settings.db"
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
    orders_router.order_rate_limiter._hits.clear()
    orders_router.track_rate_limiter._hits.clear()

    with TestClient(app) as c:
        yield c, TestingSessionLocal

    app.dependency_overrides.clear()
    get_settings.cache_clear()


def _admin_headers(client: TestClient) -> dict[str, str]:
    r = client.post("/api/admin/login", json={"username": "admin", "password": "truclam2026"})
    assert r.status_code == 200
    return {"Authorization": f"Bearer {r.json()['token']}"}


def test_admin_vietqr_settings_require_auth(client_and_session):
    client, _ = client_and_session
    assert client.get("/api/admin/payment-settings").status_code == 401
    assert client.patch(
        "/api/admin/payment-settings",
        json={"bank_id": "MB", "account_no": "0987654321", "account_name": "TEST USER"},
    ).status_code == 401


def test_admin_update_vietqr_updates_checkout_track_config_and_email(client_and_session):
    client, SessionLocal = client_and_session
    headers = _admin_headers(client)

    upd = client.patch(
        "/api/admin/payment-settings",
        headers=headers,
        json={
            "bank_id": "mb",
            "account_no": "0987 654 321",
            "account_name": "Nguyen Minh Khoa",
            "template": "compact2",
        },
    )
    assert upd.status_code == 200
    body = upd.json()
    assert body["vietqr_bank_id"] == "MB"
    assert body["vietqr_account_no"] == "0987654321"
    assert body["vietqr_account_name"] == "NGUYEN MINH KHOA"
    assert "img.vietqr.io/image/MB-0987654321-compact2.png" in body["preview_qr_url"]

    # Public payment config reflects saved DB settings
    cfg = client.get("/api/payments/config").json()
    assert cfg["vietqr_bank_id"] == "MB"
    assert cfg["vietqr_account_no"] == "0987654321"
    assert cfg["vietqr_account_name"] == "NGUYEN MINH KHOA"

    # Placing a VietQR bank order uses the new bank account immediately
    created = client.post(
        "/api/orders",
        json={
            "customer_name": "Trần Lan Anh",
            "customer_phone": "0912345678",
            "customer_email": "lananh@example.com",
            "city": "TP.HCM",
            "address": "45 Lê Lợi, Quận 1",
            "shipping_method": "standard",
            "payment_method": "bank",
            "items": [{"product_id": "den-van-may", "qty": 1}],
        },
    )
    assert created.status_code == 201
    order_data = created.json()
    assert order_data["vietqr"]["bank_id"] == "MB"
    assert order_data["vietqr"]["account_no"] == "0987654321"
    assert order_data["vietqr"]["account_name"] == "NGUYEN MINH KHOA"
    assert "img.vietqr.io/image/MB-0987654321-compact2.png" in order_data["vietqr"]["qr_url"]

    # Track endpoint also returns the updated VietQR
    tracked = client.get(f"/api/orders/track?code={order_data['order_code']}").json()
    assert tracked["vietqr"]["account_no"] == "0987654321"
    assert "MB-0987654321-compact2.png" in tracked["vietqr"]["qr_url"]

    # Email HTML template uses the updated DB VietQR settings
    with SessionLocal() as db:
        _, _, html = render_order_email_html(
            {
                "order_code": order_data["order_code"],
                "customer_name": "Trần Lan Anh",
                "customer_email": "lananh@example.com",
                "customer_phone": "0912345678",
                "city": "TP.HCM",
                "address": "45 Lê Lợi",
                "payment_method": "bank",
                "payment_status": "unpaid",
                "subtotal": order_data["totals"]["subtotal"],
                "discount": 0,
                "standard_fee": 0,
                "crate_fee": 0,
                "total": order_data["totals"]["total"],
                "items": order_data["items"],
            },
            "https://truclam.example.com",
            db=db,
        )
        assert "MB-0987654321-compact2.png" in html
        assert "NGUYEN MINH KHOA" in html


def test_admin_vietqr_validation_rejects_invalid_inputs(client_and_session):
    client, _ = client_and_session
    headers = _admin_headers(client)

    assert client.patch(
        "/api/admin/payment-settings",
        headers=headers,
        json={"bank_id": "VCB/../hack", "account_no": "12345678", "account_name": "TEST"},
    ).status_code == 422

    assert client.patch(
        "/api/admin/payment-settings",
        headers=headers,
        json={"bank_id": "MB", "account_no": "12", "account_name": "TEST"},
    ).status_code == 422

    assert client.patch(
        "/api/admin/payment-settings",
        headers=headers,
        json={"bank_id": "MB", "account_no": "12345678", "account_name": "TEST", "template": "../evil"},
    ).status_code == 422
