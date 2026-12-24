"""SQLAlchemy 2.0 database engine supporting local SQLite and cloud PostgreSQL with safe schema upgrades."""
from __future__ import annotations

from typing import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.config import get_settings


class Base(DeclarativeBase):
    pass


def normalize_database_url(url: str) -> str:
    """Rewrite Render/Neon postgres:// or postgresql:// schemes to psycopg v3 driver."""
    clean = (url or "").strip()
    if clean.startswith("postgres://"):
        return "postgresql+psycopg://" + clean[len("postgres://") :]
    if clean.startswith("postgresql://"):
        return "postgresql+psycopg://" + clean[len("postgresql://") :]
    return clean


def build_engine(database_url: str | None = None):
    raw_url = database_url or get_settings().DATABASE_URL
    url = normalize_database_url(raw_url)
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args, pool_pre_ping=True)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def ensure_order_columns(target_engine=None) -> None:
    """Safely add payment/email/user_id columns to pre-existing orders tables without losing data."""
    eng = target_engine or engine
    insp = inspect(eng)
    if "orders" not in insp.get_table_names():
        return
    existing = {c["name"] for c in insp.get_columns("orders")}
    is_pg = eng.dialect.name == "postgresql"
    ts_type = "TIMESTAMP WITH TIME ZONE" if is_pg else "DATETIME"
    json_type = "JSON" if is_pg else "TEXT"

    migrations = [
        ("user_id", "INTEGER"),
        ("payment_status", "VARCHAR(24) NOT NULL DEFAULT 'unpaid'"),
        ("payment_ref", "VARCHAR(80)"),
        ("vnp_txn_ref", "VARCHAR(64)"),
        ("paid_at", ts_type),
        ("email_status", "VARCHAR(24) NOT NULL DEFAULT 'pending'"),
        ("email_error", "TEXT"),
        ("email_sent_at", ts_type),
        ("cancel_reason", "TEXT"),
        ("cancelled_at", ts_type),
        ("completed_at", ts_type),
        ("refund_status", "VARCHAR(24) NOT NULL DEFAULT 'none'"),
        ("refund_amount", "INTEGER NOT NULL DEFAULT 0"),
        ("refund_reason", "TEXT"),
        ("refund_bank_info", json_type),
        ("refund_ref", "VARCHAR(80)"),
        ("refund_note", "TEXT"),
        ("refunded_at", ts_type),
    ]
    with eng.begin() as conn:
        for col_name, col_ddl in migrations:
            if col_name not in existing:
                conn.execute(text(f"ALTER TABLE orders ADD COLUMN {col_name} {col_ddl}"))


def init_db(target_engine=None) -> None:
    import backend.models  # noqa: F401 - register ORM tables on Base.metadata

    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    ensure_order_columns(eng)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
