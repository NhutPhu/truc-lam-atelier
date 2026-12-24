"""Tests for Task 3: Admin HMAC auth, order status stock refund/re-deduct, products CRUD, and SSRF-safe AI settings."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import create_app
from backend.models import Product
from backend.seed import seed_database


@pytest.fixture()
def admin_env(tmp_path):
    db_file = tmp_path / "admin_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        seed_database(db)

    app = create_app(init_lifespan=False)

    def override_get_db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, Session


def login_headers(client: TestClient) -> dict[str, str]:
    res = client.post("/api/admin/login", json={"username": "admin", "password": "truclam2026"})
    assert res.status_code == 200
    token = res.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def test_admin_auth_guards(admin_env):
    client, _ = admin_env
    assert client.get("/api/admin/stats").status_code == 401
    assert client.post("/api/admin/login", json={"username": "admin", "password": "wrong"}).status_code == 401

    headers = login_headers(client)
    stats = client.get("/api/admin/stats", headers=headers)
    assert stats.status_code == 200
    body = stats.json()
    assert body["total_orders"] == 3
    assert body["active_products"] == 12


def test_admin_order_cancel_restores_and_reactivate_rededucts_stock(admin_env):
    client, Session = admin_env
    headers = login_headers(client)

    # Demo order TL-2026-1003 has qty=1 of khay-tinh-tam (initial stock 15)
    r_cancel = client.patch(
        "/api/admin/orders/TL-2026-1003",
        json={"status": "cancelled"},
        headers=headers,
    )
    assert r_cancel.status_code == 200
    assert r_cancel.json()["status"] == "cancelled"

    with Session() as db:
        assert db.get(Product, "khay-tinh-tam").stock == 16

    # Re-activating from cancelled re-deducts stock back to 15
    r_craft = client.patch(
        "/api/admin/orders/TL-2026-1003",
        json={"status": "crafting"},
        headers=headers,
    )
    assert r_craft.status_code == 200
    with Session() as db:
        assert db.get(Product, "khay-tinh-tam").stock == 15


def test_admin_product_crud_and_soft_delete(admin_env):
    client, _ = admin_env
    headers = login_headers(client)

    created = client.post(
        "/api/admin/products",
        json={
            "sku": "TL-NEW-99",
            "name": 'Đèn Lồng Tre Mây "Trăng Rằm"',
            "category_slug": "den-dieu-khac",
            "base_price": 2400000,
            "stock": 8,
            "badge": "Mới",
            "short_desc": "Đèn lồng tre đan thủ công ấm áp.",
            "image": "assets/images/prod-den-van-may.jpg",
        },
        headers=headers,
    )
    assert created.status_code == 201
    pid = created.json()["id"]

    # Update price & stock
    updated = client.patch(
        f"/api/admin/products/{pid}",
        json={"base_price": 2600000, "stock": 5},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["price"] == 2600000
    assert updated.json()["stock"] == 5

    # Soft delete hides from public catalog
    deleted = client.delete(f"/api/admin/products/{pid}", headers=headers)
    assert deleted.status_code == 200
    assert client.get(f"/api/products/{pid}").status_code == 404


def test_admin_ai_settings_ssrf_whitelist(admin_env):
    client, _ = admin_env
    headers = login_headers(client)

    # Allowed URLs
    for ok_url in ["http://127.0.0.1:11434", "https://truc-lam-demo.trycloudflare.com", ""]:
        res = client.patch(
            "/api/admin/ai-settings",
            json={"ollama_base_url": ok_url, "llm_provider": "auto"},
            headers=headers,
        )
        assert res.status_code == 200, f"Should allow {ok_url}"

    # Blocked SSRF / arbitrary URLs (Review Focus #3)
    for bad_url in [
        "http://169.254.169.254/latest/meta-data",
        "https://evil.example.com",
        "http://demo.trycloudflare.com",  # must be https for trycloudflare
        "file:///etc/passwd",
    ]:
        res = client.patch(
            "/api/admin/ai-settings",
            json={"ollama_base_url": bad_url, "llm_provider": "auto"},
            headers=headers,
        )
        assert res.status_code == 400, f"Should block {bad_url}"
