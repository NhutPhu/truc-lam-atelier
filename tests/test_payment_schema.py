"""Tests for Task 1: Settings extension, users table, Order payment/email/user_id columns, and safe ALTER migration."""
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

from backend.config import get_settings
from backend.database import Base, ensure_order_columns
from backend.models import Order, User
from backend.seed import seed_database


def test_settings_expose_payment_vietqr_and_email_fields():
    s = get_settings()
    assert hasattr(s, "VNP_TMN_CODE")
    assert hasattr(s, "VNP_HASH_SECRET")
    assert hasattr(s, "VNP_PAYMENT_URL")
    assert hasattr(s, "VIETQR_BANK_ID")
    assert hasattr(s, "BREVO_API_KEY")
    assert hasattr(s, "SMTP_HOST")
    assert hasattr(s, "PUBLIC_BASE_URL")


def test_ensure_order_columns_migrates_legacy_orders_table_without_data_loss(tmp_path):
    db_file = tmp_path / "legacy_upgrade.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})

    # Simulate pre-upgrade `orders` table missing the 8 new columns
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE orders (
                    order_code VARCHAR(32) PRIMARY KEY,
                    customer_name VARCHAR(160) NOT NULL,
                    customer_phone VARCHAR(32) NOT NULL,
                    customer_email VARCHAR(160) NOT NULL,
                    city VARCHAR(120) NOT NULL,
                    address TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    shipping_method VARCHAR(20) NOT NULL DEFAULT 'standard',
                    payment_method VARCHAR(20) NOT NULL DEFAULT 'cod',
                    voucher_code VARCHAR(40),
                    subtotal INTEGER NOT NULL,
                    discount INTEGER NOT NULL DEFAULT 0,
                    standard_fee INTEGER NOT NULL DEFAULT 0,
                    crate_fee INTEGER NOT NULL DEFAULT 0,
                    total INTEGER NOT NULL,
                    status VARCHAR(24) NOT NULL DEFAULT 'pending',
                    items_json JSON NOT NULL,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO orders (
                    order_code, customer_name, customer_phone, customer_email, city, address,
                    subtotal, total, items_json, created_at, updated_at
                ) VALUES (
                    'TL-2026-9999', 'Legacy User', '0908111222', 'legacy@example.com',
                    'Hà Nội', '12 Hàng Bài', 1450000, 1450000, '[]', '2026-12-23 00:00:00', '2026-12-23 00:00:00'
                )
                """
            )
        )

    ensure_order_columns(engine)
    cols = {c["name"] for c in inspect(engine).get_columns("orders")}
    expected_new = {
        "user_id",
        "payment_status",
        "payment_ref",
        "vnp_txn_ref",
        "paid_at",
        "email_status",
        "email_error",
        "email_sent_at",
    }
    assert expected_new.issubset(cols)

    # Idempotent second call must not error and legacy row must still exist
    ensure_order_columns(engine)
    with engine.connect() as conn:
        row = conn.execute(text("SELECT order_code, payment_status FROM orders WHERE order_code='TL-2026-9999'")).first()
        assert row is not None and row[0] == "TL-2026-9999"


def test_seed_creates_demo_user_and_payment_statuses(tmp_path):
    db_file = tmp_path / "seed_v2.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        seed_database(db)
        user = db.query(User).filter(User.email == "khachhang@truclam.vn").first()
        assert user is not None
        assert db.get(Order, "TL-2026-1001").payment_status == "paid"
        assert db.get(Order, "TL-2026-1002").payment_status == "paid"
        assert db.get(Order, "TL-2026-1003").payment_status == "unpaid"
