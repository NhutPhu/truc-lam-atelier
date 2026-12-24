"""Voucher validation, server-authoritative order creation, and order tracking routes."""
from __future__ import annotations

import random

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import update
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Order, Product, Voucher
from backend.rate_limit import RateLimiter, client_ip
from backend.schemas import OrderCreateRequest, VoucherValidateRequest
from backend.services.pricing import calculate_order_totals, evaluate_voucher_totals

router = APIRouter(prefix="/api", tags=["Orders"])
order_rate_limiter = RateLimiter(max_requests=10, window_seconds=60)
track_rate_limiter = RateLimiter(max_requests=20, window_seconds=60)

STATUS_LABELS = {
    "pending": "Chờ xác nhận",
    "crafting": "Đang chuẩn bị & đóng kiện",
    "shipping": "Đang vận chuyển",
    "completed": "Hoàn tất",
    "cancelled": "Đã hủy",
}


def mask_phone(phone: str) -> str:
    clean = (phone or "").strip()
    if len(clean) <= 6:
        return "***"
    return f"{clean[:4]}***{clean[-3:]}"


def mask_address(address: str, city: str) -> str:
    parts = [p.strip() for p in (address or "").split(",") if p.strip()]
    if len(parts) >= 2:
        return f"***, {parts[-1]}, {city}"
    return f"***, {city}"


def generate_order_code(db: Session) -> str:
    for _ in range(10):
        code = f"TL-2026-{random.randint(1000, 9999)}"
        if not db.get(Order, code):
            return code
    return f"TL-2026-{random.randint(10000, 99999)}"


@router.post("/vouchers/validate")
def validate_voucher(payload: VoucherValidateRequest, db: Session = Depends(get_db)):
    return evaluate_voucher_totals(
        db=db,
        subtotal=payload.subtotal,
        shipping_method=payload.shipping_method,
        voucher_code=payload.code,
    )


@router.post("/orders", status_code=201)
def create_order(
    payload: OrderCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    order_rate_limiter.check(client_ip(request))

    calc = calculate_order_totals(
        db=db,
        items=payload.items,
        shipping_method=payload.shipping_method,
        voucher_code=payload.voucher_code,
    )

    order_code = generate_order_code(db)
    order = Order(
        order_code=order_code,
        customer_name=payload.customer_name.strip(),
        customer_phone=payload.customer_phone,
        customer_email=payload.customer_email.strip(),
        city=payload.city.strip(),
        address=payload.address.strip(),
        note=payload.note.strip(),
        shipping_method=payload.shipping_method,
        payment_method=payload.payment_method,
        voucher_code=calc["voucher_code"],
        subtotal=calc["subtotal"],
        discount=calc["discount"],
        standard_fee=calc["standard_fee"],
        crate_fee=calc["crate_fee"],
        total=calc["total"],
        status="pending",
        items_json=calc["items_snapshot"],
    )

    # Atomically deduct stock using conditional SQL UPDATE to prevent concurrent oversell (C2)
    for pid, qty in calc["qty_by_product"].items():
        res = db.execute(
            update(Product)
            .where(Product.id == pid, Product.is_active.is_(True), Product.stock >= qty)
            .values(stock=Product.stock - qty)
        )
        if res.rowcount != 1:
            db.rollback()
            prod = calc["products_by_id"][pid]
            raise HTTPException(
                status_code=400,
                detail=f'Tác phẩm "{prod.name}" vừa thay đổi tồn kho và không đủ số lượng bạn chọn.',
            )

    if calc["voucher_code"]:
        db.execute(
            update(Voucher)
            .where(Voucher.code == calc["voucher_code"])
            .values(used_count=Voucher.used_count + 1)
        )

    db.add(order)
    db.commit()
    db.refresh(order)

    return {
        "order_code": order.order_code,
        "status": order.status,
        "status_label": STATUS_LABELS.get(order.status, order.status),
        "created_at": order.created_at.isoformat(),
        "shipping_method": order.shipping_method,
        "payment_method": order.payment_method,
        "voucher_code": order.voucher_code,
        "customer": {
            "name": order.customer_name,
            "phone": order.customer_phone,
            "email": order.customer_email,
            "city": order.city,
            "address": order.address,
            "note": order.note,
        },
        "items": order.items_json,
        "totals": {
            "subtotal": order.subtotal,
            "discount": order.discount,
            "standard_fee": order.standard_fee,
            "crate_fee": order.crate_fee,
            "total": order.total,
        },
    }


@router.get("/orders/track")
def track_order(
    request: Request,
    code: str = Query(..., min_length=4, max_length=32),
    db: Session = Depends(get_db),
):
    track_rate_limiter.check(client_ip(request))
    clean_code = code.strip().upper()
    order = db.get(Order, clean_code)
    if not order:
        raise HTTPException(
            status_code=404,
            detail=f'Không tìm thấy đơn hàng "{clean_code}". Vui lòng kiểm tra lại mã đơn (VD: TL-2026-1001).',
        )

    return {
        "order_code": order.order_code,
        "status": order.status,
        "status_label": STATUS_LABELS.get(order.status, order.status),
        "created_at": order.created_at.isoformat(),
        "updated_at": order.updated_at.isoformat(),
        "customer_name": order.customer_name,
        "customer_phone_masked": mask_phone(order.customer_phone),
        "address_masked": mask_address(order.address, order.city),
        "shipping_method": order.shipping_method,
        "payment_method": order.payment_method,
        "voucher_code": order.voucher_code,
        "items": order.items_json,
        "totals": {
            "subtotal": order.subtotal,
            "discount": order.discount,
            "standard_fee": order.standard_fee,
            "crate_fee": order.crate_fee,
            "total": order.total,
        },
    }
