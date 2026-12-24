"""TDD tests for Customer Registration, Login, Profile update, and My Orders."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import create_app
from backend.seed import seed_database


@pytest.fixture()
def auth_client(tmp_path):
    db_file = tmp_path / "customer_auth.db"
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
        yield client


def test_register_login_profile_and_my_orders(auth_client):
    # 1. Register new customer
    reg = auth_client.post(
        "/api/auth/register",
        json={
            "full_name": "Phạm Thu Hà",
            "email": "Ha.Pham@Example.com",
            "phone": "0909888777",
            "password": "matkhaumanh123",
        },
    )
    assert reg.status_code == 201
    body = reg.json()
    assert body["user"]["email"] == "ha.pham@example.com"
    assert "password" not in body["user"]
    token = body["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Duplicate email rejected with 400
    dup = auth_client.post(
        "/api/auth/register",
        json={"full_name": "Dup", "email": "ha.pham@example.com", "phone": "0909888777", "password": "matkhaumanh123"},
    )
    assert dup.status_code == 400

    # 2. Login with wrong password -> 401; correct password -> 200
    assert auth_client.post("/api/auth/login", json={"email": "ha.pham@example.com", "password": "wrong"}).status_code == 401
    ok_login = auth_client.post("/api/auth/login", json={"email": "HA.PHAM@example.com", "password": "matkhaumanh123"})
    assert ok_login.status_code == 200

    # 3. Profile read & update
    me = auth_client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["full_name"] == "Phạm Thu Hà"

    upd = auth_client.patch("/api/auth/me", json={"full_name": "Phạm Thu Hà (VIP)", "phone": "0912345678"}, headers=headers)
    assert upd.status_code == 200
    assert upd.json()["full_name"] == "Phạm Thu Hà (VIP)"

    # 4. Customer token MUST NOT access admin routes
    assert auth_client.get("/api/admin/stats", headers=headers).status_code == 403

    # 5. Placing order while logged in links it to /api/auth/my-orders
    ord_res = auth_client.post(
        "/api/orders",
        json={
            "customer_name": "Phạm Thu Hà",
            "customer_phone": "0912345678",
            "customer_email": "ha.pham@example.com",
            "city": "Hà Nội",
            "address": "15 Lý Thường Kiệt, Hoàn Kiếm",
            "shipping_method": "standard",
            "payment_method": "cod",
            "items": [{"product_id": "khay-tinh-tam", "size_label": "Tiêu chuẩn (44 × 26cm)", "finish_id": "hun-nau-tram", "qty": 1}],
        },
        headers=headers,
    )
    assert ord_res.status_code == 201
    code = ord_res.json()["order_code"]

    my_orders = auth_client.get("/api/auth/my-orders", headers=headers)
    assert my_orders.status_code == 200
    assert any(o["order_code"] == code for o in my_orders.json()["orders"])

    # 6. Demo seeded account can log in and see seeded order TL-2026-1003
    demo_login = auth_client.post("/api/auth/login", json={"email": "khachhang@truclam.vn", "password": "truclam123"})
    assert demo_login.status_code == 200
    demo_orders = auth_client.get(
        "/api/auth/my-orders",
        headers={"Authorization": f"Bearer {demo_login.json()['token']}"},
    )
    assert any(o["order_code"] == "TL-2026-1003" for o in demo_orders.json()["orders"])
