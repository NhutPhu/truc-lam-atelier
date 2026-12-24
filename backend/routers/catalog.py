"""Public storefront catalog and product filtering routes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Category, Product, Voucher
from backend.seed import load_frontend_catalog
from backend.services.pricing import normalize_vi, serialize_product

router = APIRouter(prefix="/api", tags=["Catalog"])

TAG_BADGE_MAP = {
    "moi": "Mới",
    "ban-chay": "Bán chạy",
    "gioi-han": "Giới hạn",
}


@router.get("/catalog")
def get_catalog(db: Session = Depends(get_db)):
    """Return full storefront catalog matching window.TrucLam.DATA shape."""
    static_meta = load_frontend_catalog()
    cats = db.query(Category).order_by(Category.sort_order.asc()).all()
    prods = (
        db.query(Product)
        .filter(Product.is_active.is_(True))
        .order_by(Product.is_featured.desc(), Product.created_at.asc())
        .all()
    )
    vouchers = db.query(Voucher).filter(Voucher.is_active.is_(True)).all()

    return {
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
