"""Tests for Task 1: database URL normalization, 6-table schema, and idempotent seeding."""
import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker

from backend.database import Base, normalize_database_url
from backend.models import AppSetting, Category, ChatLog, Order, Product, Voucher
from backend.seed import seed_database


def test_normalize_database_url_rewrites_postgres_schemes():
    assert normalize_database_url("postgres://u:p@host:5432/db") == "postgresql+psycopg://u:p@host:5432/db"
    assert normalize_database_url("postgresql://u:p@host/db?sslmode=require") == "postgresql+psycopg://u:p@host/db?sslmode=require"
    assert normalize_database_url("postgresql+psycopg://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("sqlite:///./truc_lam.db") == "sqlite:///./truc_lam.db"


def test_schema_creates_all_six_tables_and_seed_is_idempotent(tmp_path):
    db_file = tmp_path / "test_seed.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)

    tables = set(inspect(engine).get_table_names())
    assert {"categories", "products", "vouchers", "orders", "chat_logs", "app_settings"}.issubset(tables)

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        first = seed_database(db)
        assert db.query(Category).count() == 5
        assert db.query(Product).count() == 12
        assert db.query(Voucher).count() == 3
        assert db.query(Order).count() == 3
        assert first["products"] == 12

        # Verify every product has non-empty spaces_json and valid positive stock
        for prod in db.query(Product).all():
            assert isinstance(prod.spaces_json, list) and len(prod.spaces_json) >= 1
            assert prod.stock >= 1
            assert isinstance(prod.sizes_json, list) and prod.sizes_json[0]["priceDelta"] == 0

        # Idempotent second run must not duplicate rows
        seed_database(db)
        assert db.query(Category).count() == 5
        assert db.query(Product).count() == 12
        assert db.query(Voucher).count() == 3
        assert db.query(Order).count() == 3
