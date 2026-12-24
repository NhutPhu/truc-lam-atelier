"""Tests for Task 2: Catalog API, Server-side Pricing, Voucher Validation, Orders, and Tracking."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import create_app
from backend.models import Product
from backend.seed import seed_database


@pytest.fixture()
def client_and_session(tmp_path):
    db_file = tmp_path / "orders_test.db"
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


def test_catalog_and_product_filters(client_and_session):
    client, _ = client_and_session
    res = client.get("/api/catalog")
    assert res.status_code == 200
    body = res.json()
    assert len(body["CATEGORIES"]) == 5
    assert len(body["FINISHES"]) == 4
    assert len(body["PRODUCTS"]) == 12

    lamps = client.get("/api/products", params={"category": "den-dieu-khac", "max_price": 3500000})
    assert lamps.status_code == 200
    assert len(lamps.json()["products"]) == 2

    limited = client.get("/api/products", params={"tag": "gioi-han"})
    assert limited.status_code == 200
    assert len(limited.json()["products"]) == 2

    missing = client.get("/api/products/nonexistent-id")
    assert missing.status_code == 404


def test_voucher_validation_rules(client_and_session):
    client, _ = client_and_session

    # TRUCLAM10 takes 10% off subtotal
    r1 = client.post(
        "/api/vouchers/validate",
        json={"code": " truclam10 ", "subtotal": 4200000, "shipping_method": "crate"},
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["valid"] is True
    assert d1["discount"] == 420000
    assert d1["standard_fee"] == 0
    assert d1["crate_fee"] == 120000
    assert d1["total"] == 3900000

    # FREESHIP waives 45,000 standard fee ONLY, keeping 120,000 wooden crate fee explicit
    r2 = client.post(
        "/api/vouchers/validate",
        json={"code": "freeship", "subtotal": 1450000, "shipping_method": "crate"},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["valid"] is True
    assert d2["standard_fee"] == 0
    assert d2["crate_fee"] == 120000
    assert d2["total"] == 1570000

    # Invalid voucher
    r3 = client.post(
        "/api/vouchers/validate",
        json={"code": "INVALID99", "subtotal": 1450000, "shipping_method": "standard"},
    )
    assert r3.status_code == 200
    assert r3.json()["valid"] is False


def test_order_creation_server_side_pricing_stock_and_tracking(client_and_session):
    client, Session = client_and_session

    # Client tries to pass a tampered unit_price=1; server must compute 4,200,000 + 1,400,000 = 5,600,000
    payload = {
        "customer_name": "Nguyễn Minh An",
        "customer_phone": "0908123456",
        "customer_email": "an@example.com",
        "city": "TP. Hồ Chí Minh",
        "address": "48 Xuân Thủy, Thảo Điền, Thủ Đức",
        "note": "Giao giờ hành chính",
        "shipping_method": "crate",
        "payment_method": "bank",
        "voucher_code": " truclam10 ",
        "items": [
            {
                "product_id": "den-van-may",
                "size_label": "Cỡ đại (Ø 92cm)",
                "finish_id": "hun-nau-tram",
                "qty": 2,
                "unit_price": 1,
            }
        ],
    }
    res = client.post("/api/orders", json=payload)
    assert res.status_code == 201
    order = res.json()
    assert order["order_code"].startswith("TL-2026-")
    assert order["totals"]["subtotal"] == 11200000
    assert order["totals"]["discount"] == 1120000
    assert order["totals"]["standard_fee"] == 0
    assert order["totals"]["crate_fee"] == 120000
    assert order["totals"]["total"] == 10200000

    # Stock deducted from 15 -> 13
    with Session() as db:
        prod = db.get(Product, "den-van-may")
        assert prod.stock == 13

    # Oversell rejected with 400
    oversell = dict(payload)
    oversell["items"] = [
        {"product_id": "den-van-may", "size_label": "Tiêu chuẩn (Ø 68cm)", "finish_id": "hun-mat-ong", "qty": 99}
    ]
    r_over = client.post("/api/orders", json=oversell)
    assert r_over.status_code == 400

    # Track order masks PII (phone & address)
    tr = client.get("/api/orders/track", params={"code": order["order_code"]})
    assert tr.status_code == 200
    t_body = tr.json()
    assert t_body["order_code"] == order["order_code"]
    assert t_body["status"] == "pending"
    assert "***" in t_body["customer_phone_masked"]
    assert "0908123456" not in t_body["customer_phone_masked"]

    assert client.get("/api/orders/track", params={"code": "TL-2026-0000"}).status_code == 404
