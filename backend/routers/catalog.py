"""Public storefront catalog and product filtering routes."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import time

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Category, Order, Product, Voucher
from backend.seed import load_frontend_catalog
from backend.services.pricing import normalize_vi, serialize_product

router = APIRouter(prefix="/api", tags=["Catalog"])

_CATALOG_CACHE_TTL_SECONDS = 60.0
_catalog_cache: dict[int, tuple[float, dict]] = {}


def invalidate_catalog_cache() -> None:
    """Clear in-memory catalog cache whenever products, vouchers, or stock change."""
    _catalog_cache.clear()

TAG_BADGE_MAP = {
    "moi": "Mới",
    "ban-chay": "Bán chạy",
    "gioi-han": "Giới hạn",
}


@router.get("/catalog")
def get_catalog(db: Session = Depends(get_db)):
    """Return full storefront catalog matching window.TrucLam.DATA shape (60s in-memory cache)."""
    bind_key = id(db.get_bind())
    now = time.monotonic()
    cached = _catalog_cache.get(bind_key)
    if cached and (now - cached[0]) < _CATALOG_CACHE_TTL_SECONDS:
        return cached[1]

    from backend.routers.orders import release_expired_vnpay_orders
    release_expired_vnpay_orders(db)

    static_meta = load_frontend_catalog()
    cats = db.query(Category).order_by(Category.sort_order.asc()).all()
    prods = (
        db.query(Product)
        .filter(Product.is_active.is_(True))
        .order_by(Product.is_featured.desc(), Product.created_at.asc())
        .all()
    )
    vouchers = db.query(Voucher).filter(Voucher.is_active.is_(True)).all()

    payload = {
        "CATEGORIES": [
            {
                "slug": c.slug,
                "name": c.name,
                "shortName": c.short_name,
                "tagline": c.tagline,
                "image": c.image,
            }
            for c in cats
        ],
        "FINISHES": static_meta["FINISHES"],
        "PRODUCTS": [serialize_product(p) for p in prods],
        "LOOKBOOK_HOTSPOTS": static_meta["LOOKBOOK_HOTSPOTS"],
        "VOUCHERS": {
            v.code: {"type": v.type, "value": v.value, "label": v.label}
            for v in vouchers
        },
        "TESTIMONIALS": static_meta["TESTIMONIALS"],
    }
    _catalog_cache[bind_key] = (now, payload)
    return payload


@router.get("/products")
def list_products(
    category: str | None = Query(default=None),
    finish: str | None = Query(default=None),
    tag: str | None = Query(default=None),
    min_price: int | None = Query(default=None, ge=0),
    max_price: int | None = Query(default=None, ge=0),
    search: str | None = Query(default=None),
    sort: str = Query(default="featured"),
    db: Session = Depends(get_db),
):
    q = db.query(Product).filter(Product.is_active.is_(True))
    if category and category != "all":
        q = q.filter(Product.category_slug == category)
    if min_price is not None:
        q = q.filter(Product.base_price >= min_price)
    if max_price is not None:
        q = q.filter(Product.base_price <= max_price)

    rows = q.all()

    if finish and finish != "all":
        rows = [p for p in rows if finish in (p.finishes_json or [])]

    if tag and tag != "all":
        norm_tag = normalize_vi(tag).replace(" ", "-")
        expected_badge = TAG_BADGE_MAP.get(norm_tag)
        if expected_badge:
            rows = [p for p in rows if p.badge == expected_badge]

    if search and search.strip():
        needle = normalize_vi(search)
        rows = [
            p
            for p in rows
            if needle
            in normalize_vi(f"{p.name} {p.short_desc} {p.material} {p.village} {p.artisan}")
        ]

    if sort == "price-asc":
        rows.sort(key=lambda p: p.base_price)
    elif sort == "price-desc":
        rows.sort(key=lambda p: p.base_price, reverse=True)
    elif sort == "newest":
        badge_rank = {"Mới": 2, "Giới hạn": 1}
        rows.sort(key=lambda p: (badge_rank.get(p.badge or "", 0), p.created_at), reverse=True)
    else:
        rows.sort(key=lambda p: (1 if p.is_featured else 0, p.rating), reverse=True)

    return {"count": len(rows), "products": [serialize_product(p) for p in rows]}


@router.get("/products/{product_id}")
def get_product(product_id: str, db: Session = Depends(get_db)):
    prod = db.get(Product, product_id)
    if not prod or not prod.is_active:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác phẩm này.")
    return serialize_product(prod)


@router.get("/fund-summary")
def get_public_fund_summary(db: Session = Depends(get_db)):
    """Public anonymized 2% Quỹ Đồng Hành Nếp Tre ledger (no customer PII), separating >7-day disbursable orders."""
    orders = db.query(Order).order_by(Order.created_at.desc()).all()
    now_utc = datetime.now(timezone.utc)
    cutoff_7d = now_utc - timedelta(days=7)

    def _order_ref_utc(o: Order) -> datetime:
        dt = o.completed_at or o.updated_at or o.created_at
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)

    eligible = [
        o
        for o in orders
        if o.status == "completed"
        and o.payment_status == "paid"
        and o.refund_status not in ("pending", "requested", "refunded")
    ]
    disbursable = [o for o in eligible if _order_ref_utc(o) <= cutoff_7d]
    pending_7d = [o for o in eligible if _order_ref_utc(o) > cutoff_7d]
    excluded = [
        o
        for o in orders
        if o.status == "cancelled"
        or o.payment_status in ("refund_pending", "refunded")
        or o.refund_status in ("pending", "requested", "refunded")
    ]
    eligible_revenue = sum(int(o.total) for o in eligible)
    disbursable_revenue = sum(int(o.total) for o in disbursable)
    pending_7d_revenue = sum(int(o.total) for o in pending_7d)
    return {
        "recipient": "Hội Bảo trợ Người khuyết tật và Trẻ mồ côi TP. Hồ Chí Minh",
        "rate_percent": 2,
        "eligible_orders_count": len(eligible),
        "eligible_revenue": eligible_revenue,
        "fund_2pct_total": int(round(eligible_revenue * 0.02)),
        "disbursable_orders_count": len(disbursable),
        "disbursable_revenue": disbursable_revenue,
        "fund_2pct_disbursable": int(round(disbursable_revenue * 0.02)),
        "pending_7d_orders_count": len(pending_7d),
        "pending_7d_revenue": pending_7d_revenue,
        "fund_2pct_pending_7d": int(round(pending_7d_revenue * 0.02)),
        "excluded_orders_count": len(excluded),
        "eligible_orders": [
            {
                "order_code": o.order_code,
                "recorded_at": _order_ref_utc(o).isoformat(),
                "total": int(o.total),
                "fund_contribution": int(round(int(o.total) * 0.02)),
                "fund_stage": "disbursable" if _order_ref_utc(o) <= cutoff_7d else "pending_7d",
            }
            for o in eligible[:30]
        ],
    }
