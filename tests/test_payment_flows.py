"""TDD tests for VNPay Return/IPN/Retry/Simulator, Dynamic VietQR, Order Email Dispatch, and Admin Payment/Resend."""
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import create_app
from backend.models import Order
from backend.routers import orders as orders_router
from backend.seed import seed_database
from backend.services.vnpay import build_signed_return_callback_url


@pytest.fixture()
def pay_env(tmp_path):
    db_file = tmp_path / "payment_flows.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        seed_database(db)

    orders_router.order_rate_limiter.reset()
    orders_router.track_rate_limiter.reset()
    app = create_app(init_lifespan=False)

    def override_get_db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, Session


def _base_order_payload(payment_method="vnpay"):
    return {
        "customer_name": "Nguyễn Minh An",
        "customer_phone": "0908123456",
        "customer_email": "an@example.com",
        "city": "TP. Hồ Chí Minh",
        "address": "48 Xuân Thủy, Thảo Điền",
        "shipping_method": "standard",
        "payment_method": payment_method,
        "items": [{"product_id": "khay-tinh-tam", "size_label": "Tiêu chuẩn (44 × 26cm)", "finish_id": "hun-nau-tram", "qty": 1}],
    }


def _admin_headers(client):
    tok = client.post("/api/admin/login", json={"username": "admin", "password": "truclam2026"}).json()["token"]
    return {"Authorization": f"Bearer {tok}"}


def test_bank_order_returns_dynamic_vietqr_and_schedules_email(pay_env):
    client, _ = pay_env
    with patch("backend.routers.orders.dispatch_order_email_task") as mock_email:
        res = client.post("/api/orders", json=_base_order_payload("bank"))
        assert res.status_code == 201
        body = res.json()
        assert body["payment_status"] == "unpaid"
        assert body["vietqr"] is not None
        assert f"addInfo={body['order_code']}" in body["vietqr"]["qr_url"]
        assert f"amount={body['totals']['total']}" in body["vietqr"]["qr_url"]
        assert mock_email.call_count == 1


def test_vnpay_full_lifecycle_idempotency_security_and_revenue_exclusion(pay_env):
    client, Session = pay_env
    headers = _admin_headers(client)
    rev_before = client.get("/api/admin/stats", headers=headers).json()["total_revenue"]

    with patch("backend.routers.orders.dispatch_order_email_task") as mock_order_mail, \
         patch("backend.routers.payments.dispatch_order_email_task") as mock_pay_mail:
        # 1. Create VNPay order -> pending_online, NO email yet, excluded from revenue
        res = client.post("/api/orders", json=_base_order_payload("vnpay"))
        assert res.status_code == 201
        body = res.json()
        code = body["order_code"]
        assert body["payment_status"] == "pending_online"
        assert body["payment_url"]
        assert mock_order_mail.call_count == 0
        assert client.get("/api/admin/stats", headers=headers).json()["total_revenue"] == rev_before

        with Session() as db:
            txn_ref = db.get(Order, code).vnp_txn_ref
            total = db.get(Order, code).total

        # 2. Forged signature on IPN -> RspCode 97
        bad_sig = client.get(
            "/api/payments/vnpay/ipn",
            params={"vnp_TxnRef": txn_ref, "vnp_Amount": str(total * 100), "vnp_ResponseCode": "00", "vnp_TransactionStatus": "00", "vnp_SecureHash": "forged"},
        )
        assert bad_sig.json()["RspCode"] == "97"

        # 3. Signed URL with tampered amount -> RspCode 04
        wrong_amt_url = build_signed_return_callback_url("http://testserver", txn_ref, 1000, "00")
        wrong_qs = {k: v[0] for k, v in parse_qs(urlparse(wrong_amt_url).query).items()}
        assert client.get("/api/payments/vnpay/ipn", params=wrong_qs).json()["RspCode"] == "04"

        # 4. Valid signed VNPay Return (00) -> marks paid, advances pending->crafting, sends email ONCE, redirects to payment-result.html
        ok_url = build_signed_return_callback_url("http://testserver", txn_ref, total, "00", transaction_no="VNP778899")
        ok_qs = {k: v[0] for k, v in parse_qs(urlparse(ok_url).query).items()}
        ret = client.get("/api/payments/vnpay/return", params=ok_qs, follow_redirects=False)
        assert ret.status_code == 302
        assert f"/payment-result.html?code={code}&status=paid" in ret.headers["location"]
        assert mock_pay_mail.call_count == 1

        with Session() as db:
            o = db.get(Order, code)
            assert o.payment_status == "paid"
            assert o.payment_ref == "VNP778899"
            assert o.status == "crafting"

        # 5. Subsequent IPN with same 00 callback -> idempotent RspCode 02, NO duplicate email
        ipn_dup = client.get("/api/payments/vnpay/ipn", params=ok_qs)
        assert ipn_dup.json()["RspCode"] == "02"
        assert mock_pay_mail.call_count == 1

        # Revenue now includes paid VNPay order
        assert client.get("/api/admin/stats", headers=headers).json()["total_revenue"] == rev_before + total


def test_vnpay_failure_retry_unique_txn_ref_and_cancelled_guard(pay_env):
    client, Session = pay_env
    headers = _admin_headers(client)

    res = client.post("/api/orders", json=_base_order_payload("vnpay"))
    code = res.json()["order_code"]
    with Session() as db:
        first_ref = db.get(Order, code).vnp_txn_ref
        total = db.get(Order, code).total

    # Retry while still pending_online generates a brand-new unique vnp_txn_ref
    retry = client.post(f"/api/payments/vnpay/retry/{code}")
    assert retry.status_code == 200
    second_ref = retry.json()["vnp_txn_ref"]
    assert second_ref != first_ref

    # Retry rejected on COD order
    assert client.post("/api/payments/vnpay/retry/TL-2026-1003").status_code == 400

    # Customer cancels VNPay (24) -> immediately cancels draft, restores stock, and hides from Admin/Track
    cancel_url = build_signed_return_callback_url("http://testserver", second_ref, total, "24")
    cancel_qs = {k: v[0] for k, v in parse_qs(urlparse(cancel_url).query).items()}
    ret = client.get("/api/payments/vnpay/return", params=cancel_qs, follow_redirects=False)
    assert ret.status_code == 302
    assert "status=failed" in ret.headers["location"]

    # Cancelled VNPay attempt must NOT allow retry and must NOT appear in Admin orders or public track
    assert client.post(f"/api/payments/vnpay/retry/{code}").status_code == 400
    assert client.get("/api/orders/track", params={"code": code}).status_code == 404
    admin_codes = [o["order_code"] for o in client.get("/api/admin/orders", headers=headers).json()["orders"]]
    assert code not in admin_codes

    # Late 00 IPN on cancelled VNPay draft must NOT mark it paid; flags refund_pending (RspCode 02)
    late_url = build_signed_return_callback_url("http://testserver", second_ref, total, "00")
    late_qs = {k: v[0] for k, v in parse_qs(urlparse(late_url).query).items()}
    assert client.get("/api/payments/vnpay/ipn", params=late_qs).json()["RspCode"] == "02"
    with Session() as db:
        assert db.get(Order, code).status == "cancelled"
        assert db.get(Order, code).payment_status != "paid"

    # Admin cannot mark cancelled order as paid (400)
    assert client.patch(
        f"/api/admin/orders/{code}/payment",
        json={"payment_status": "paid", "send_email": False},
        headers=headers,
    ).status_code == 400


def test_admin_confirm_payment_and_resend_email(pay_env):
    client, _ = pay_env
    headers = _admin_headers(client)

    with patch("backend.routers.admin.send_order_email", return_value={"status": "sent", "provider": "brevo", "error": None}) as mock_send:
        r_pay = client.patch(
            "/api/admin/orders/TL-2026-1003/payment",
            json={"payment_status": "paid", "send_email": True},
            headers=headers,
        )
        assert r_pay.status_code == 200
        assert r_pay.json()["payment_status"] == "paid"
        assert mock_send.call_count == 1

        r_resend = client.post("/api/admin/orders/TL-2026-1003/resend-email", headers=headers)
        assert r_resend.status_code == 200
        assert r_resend.json()["email_status"] == "sent"
        assert mock_send.call_count == 2
