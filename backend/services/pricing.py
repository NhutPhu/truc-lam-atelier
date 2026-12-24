"""Server-side pricing, voucher calculation, and product serialization."""
from __future__ import annotations

import unicodedata
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from backend.models import Product, Voucher
from backend.seed import load_frontend_catalog

FREESHIP_THRESHOLD = 2000000
STANDARD_SHIPPING_FEE = 45000
WOODEN_CRATE_FEE = 120000


def normalize_vi(text: str) -> str:
    s = unicodedata.normalize("NFD", str(text or "").lower())
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return s.replace("đ", "d").strip()


def get_finish_map() -> dict[str, dict[str, str]]:
    data = load_frontend_catalog()
    return {f["id"]: f for f in data["FINISHES"]}


def serialize_product(p: Product) -> dict[str, Any]:
    return {
        "id": p.id,
        "sku": p.sku,
        "name": p.name,
        "category": p.category_slug,
        "price": p.base_price,
        "badge": p.badge,
        "isFeatured": p.is_featured,
        "isActive": p.is_active,
        "stock": p.stock,
        "rating": p.rating,
        "reviewCount": p.review_count,
        "shortDesc": p.short_desc,
        "story": p.story,
        "artisan": p.artisan,
        "village": p.village,
        "craftHours": p.craft_hours,
        "material": p.material,
        "dimensions": p.dimensions,
        "weight": p.weight,
        "care": p.care,
        "image": p.image,
        "gallery": p.gallery_json or [p.image],
        "finishes": p.finishes_json or ["hun-mat-ong"],
        "sizes": p.sizes_json or [{"label": "Tiêu chuẩn", "priceDelta": 0, "dimensions": p.dimensions}],
        "spaces": p.spaces_json or ["phong-khach"],
    }


def evaluate_voucher_totals(
    db: Session,
    subtotal: int,
    shipping_method: str,
    voucher_code: str | None,
) -> dict[str, Any]:
    clean_code = (voucher_code or "").strip().upper()
    voucher = None
    voucher_valid = False
    voucher_message = ""

    if clean_code:
        v = db.get(Voucher, clean_code)
        if v and v.is_active:
            voucher = v
            voucher_valid = True
            extra = (
                " (Áp dụng cho phí vận chuyển tiêu chuẩn; phụ phí đóng kiện gỗ giữ nguyên)"
                if v.type == "freeship" and shipping_method == "crate"
                else ""
            )
            voucher_message = f"Đã áp dụng {v.code}: {v.label}{extra}"
        else:
            voucher_message = f'Mã "{clean_code}" không hợp lệ hoặc đã hết hạn.'

    discount = 0
    if voucher and voucher.type == "percent":
        discount = round((subtotal * voucher.value) / 100)

    qualifies_free_std = subtotal >= FREESHIP_THRESHOLD or (
        voucher is not None and voucher.type == "freeship"
    )
    standard_fee = 0 if qualifies_free_std else STANDARD_SHIPPING_FEE
    crate_fee = WOODEN_CRATE_FEE if shipping_method == "crate" else 0
    total = max(0, subtotal - discount + standard_fee + crate_fee)

    return {
        "valid": voucher_valid,
        "code": voucher.code if voucher else None,
        "label": voucher.label if voucher else None,
        "message": voucher_message,
        "subtotal": subtotal,
        "discount": discount,
        "standard_fee": standard_fee,
        "crate_fee": crate_fee,
        "total": total,
    }


def calculate_order_totals(
    db: Session,
    items: list[Any],
    shipping_method: str,
    voucher_code: str | None = None,
) -> dict[str, Any]:
    """Resolve products from DB, verify stock, and compute authoritative totals."""
    finish_map = get_finish_map()
    snapshots: list[dict[str, Any]] = []
    qty_by_product: dict[str, int] = {}
    products_by_id: dict[str, Product] = {}
    subtotal = 0

    for item in items:
        pid = item.product_id if hasattr(item, "product_id") else item["product_id"]
        size_label = item.size_label if hasattr(item, "size_label") else item.get("size_label", "")
        finish_id = item.finish_id if hasattr(item, "finish_id") else item.get("finish_id", "")
        qty = int(item.qty if hasattr(item, "qty") else item["qty"])

        prod = products_by_id.get(pid) or db.get(Product, pid)
        if not prod or not prod.is_active:
            raise HTTPException(status_code=400, detail=f"Tác phẩm '{pid}' không còn kinh doanh.")
        products_by_id[pid] = prod
        qty_by_product[pid] = qty_by_product.get(pid, 0) + qty

        sizes = prod.sizes_json or [{"label": "Tiêu chuẩn", "priceDelta": 0, "dimensions": prod.dimensions}]
        if size_label:
            matched_size = next((s for s in sizes if s.get("label") == size_label), None)
            if matched_size is None:
                raise HTTPException(
                    status_code=400,
                    detail=f'Kích thước "{size_label}" không tồn tại cho tác phẩm "{prod.name}".',
                )
        else:
            matched_size = sizes[0]

        finishes = prod.finishes_json or ["hun-mat-ong"]
        if finish_id:
            if finish_id not in finishes:
                raise HTTPException(
                    status_code=400,
                    detail=f'Tông tre "{finish_id}" không khả dụng cho tác phẩm "{prod.name}".',
                )
            matched_finish_id = finish_id
        else:
            matched_finish_id = finishes[0]
        finish_name = finish_map.get(matched_finish_id, {}).get("name", "Tre hun mật ong")

        unit_price = max(0, int(prod.base_price) + int(matched_size.get("priceDelta", 0)))
        subtotal += unit_price * qty

        snapshots.append(
            {
                "product_id": prod.id,
                "name": prod.name,
                "sku": prod.sku,
                "image": prod.image,
                "size_label": matched_size["label"],
                "finish_id": matched_finish_id,
                "finish_name": finish_name,
                "unit_price": unit_price,
                "qty": qty,
            }
        )

    for pid, total_qty in qty_by_product.items():
        prod = products_by_id[pid]
        if total_qty > prod.stock:
            raise HTTPException(
                status_code=400,
                detail=f'Tác phẩm "{prod.name}" chỉ còn {prod.stock} sản phẩm trong xưởng (bạn đang chọn {total_qty}).',
            )

    clean_code = (voucher_code or "").strip().upper()
    pricing = evaluate_voucher_totals(db, subtotal, shipping_method, clean_code)
    if clean_code and not pricing["valid"]:
        raise HTTPException(status_code=400, detail=pricing["message"])

    return {
        "items_snapshot": snapshots,
        "qty_by_product": qty_by_product,
        "products_by_id": products_by_id,
        "subtotal": pricing["subtotal"],
        "discount": pricing["discount"],
        "standard_fee": pricing["standard_fee"],
        "crate_fee": pricing["crate_fee"],
        "total": pricing["total"],
        "voucher_code": pricing["code"],
        "voucher_label": pricing["label"],
    }
