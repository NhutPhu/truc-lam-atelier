"""SQLAlchemy 2.0 ORM models (6 tables) for TRÚC LÂM Atelier."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from backend.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Category(Base):
    __tablename__ = "categories"

    slug: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    short_name: Mapped[str] = mapped_column(String(80), nullable=False)
    tagline: Mapped[str] = mapped_column(Text, nullable=False, default="")
    image: Mapped[str] = mapped_column(String(255), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    sku: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category_slug: Mapped[str] = mapped_column(String(64), ForeignKey("categories.slug"), nullable=False, index=True)
    base_price: Mapped[int] = mapped_column(Integer, nullable=False)
    badge: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_featured: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    stock: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    rating: Mapped[float] = mapped_column(Float, nullable=False, default=4.9)
    review_count: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    short_desc: Mapped[str] = mapped_column(Text, nullable=False, default="")
    story: Mapped[str] = mapped_column(Text, nullable=False, default="")
    artisan: Mapped[str] = mapped_column(String(160), nullable=False, default="Nghệ nhân Xưởng Phú Vinh")
    village: Mapped[str] = mapped_column(String(160), nullable=False, default="Làng nghề Phú Vinh, Hà Nội")
    craft_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    material: Mapped[str] = mapped_column(Text, nullable=False, default="Tre già hun khói tự nhiên")
    dimensions: Mapped[str] = mapped_column(String(160), nullable=False, default="Tiêu chuẩn")
    weight: Mapped[str] = mapped_column(String(64), nullable=False, default="1.5 kg")
    care: Mapped[str] = mapped_column(Text, nullable=False, default="Lau khô bằng chổi lông mềm, tránh ẩm ướt trực tiếp.")
    image: Mapped[str] = mapped_column(String(255), nullable=False)
    gallery_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    finishes_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    sizes_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    spaces_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Voucher(Base):
    __tablename__ = "vouchers"

    code: Mapped[str] = mapped_column(String(40), primary_key=True)
    type: Mapped[str] = mapped_column(String(20), nullable=False)  # 'percent' | 'freeship'
    value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    used_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(160), unique=True, nullable=False, index=True)
    phone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="customer")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class Order(Base):
    __tablename__ = "orders"

    order_code: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    customer_name: Mapped[str] = mapped_column(String(160), nullable=False)
    customer_phone: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_email: Mapped[str] = mapped_column(String(160), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str] = mapped_column(Text, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    shipping_method: Mapped[str] = mapped_column(String(20), nullable=False, default="standard")
    payment_method: Mapped[str] = mapped_column(String(20), nullable=False, default="cod")
    payment_status: Mapped[str] = mapped_column(String(24), nullable=False, default="unpaid", index=True)
    payment_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    vnp_txn_ref: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    email_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voucher_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)
    discount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    standard_fee: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    crate_fee: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending", index=True)
    cancel_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refund_status: Mapped[str] = mapped_column(String(24), nullable=False, default="none", index=True)
    refund_amount: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    refund_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    refund_bank_info: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    refund_ref: Mapped[str | None] = mapped_column(String(80), nullable=True)
    refund_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    items_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class ChatLog(Base):
    __tablename__ = "chat_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, default="anonymous", index=True)
    user_message: Mapped[str] = mapped_column(Text, nullable=False)
    assistant_reply: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_product_ids_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    retrieved_sources_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    provider_used: Mapped[str] = mapped_column(String(32), nullable=False, default="rag_only")
    retrieval_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="lexical_structured")
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
