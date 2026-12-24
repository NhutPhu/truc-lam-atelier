"""Voucher validation, server-authoritative order creation (VNPay/VietQR/COD + Email), and order tracking."""
from __future__ import annotations

import random

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from backend.auth import optional_customer
from backend.database import get_db
from backend.models import Order, Product, Voucher
from backend.rate_limit import RateLimiter, client_ip
from backend.routers.catalog import invalidate_catalog_cache
from backend.routers.payments import create_payment_url_for_order, resolve_public_base_url
from backend.schemas import OrderCreateRequest, VoucherValidateRequest
from backend.services.mailer import PAYMENT_STATUS_LABELS, dispatch_order_email_task
from backend.services.pricing import calculate_order_totals, evaluate_voucher_totals
from backend.services.vietqr import build_vietqr_info
from backend.services.vnpay import make_txn_ref

router = APIRouter(prefix="/api", tags=["Orders"])
order_rate_limiter = RateLimiter(max_requests=10, window_seconds=60)
track_rate_limiter = RateLimiter(max_requests=20, window_seconds=60)

STATUS_LABELS = {
    "pending": "Chờ xác nhận",
    "crafting": "Kiểm hàng và đóng gói 3 lớp",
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
    background_tasks: BackgroundTasks,
    customer_claims: dict | None = Depends(optional_customer),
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
    is_vnpay = payload.payment_method == "vnpay"
    txn_ref = make_txn_ref(order_code) if is_vnpay else None

    order = Order(
        order_code=order_code,
        user_id=int(customer_claims["uid"]) if customer_claims else None,
        customer_name=payload.customer_name.strip(),
        customer_phone=payload.customer_phone,
        customer_email=payload.customer_email.strip().lower(),
        city=payload.city.strip(),
        address=payload.address.strip(),
        note=payload.note.strip(),
        shipping_method=payload.shipping_method,
        payment_method=payload.payment_method,
        payment_status="pending_online" if is_vnpay else "unpaid",
        vnp_txn_ref=txn_ref,
        email_status="pending",
        voucher_code=calc["voucher_code"],
        subtotal=calc["subtotal"],
        discount=calc["discount"],
        standard_fee=calc["standard_fee"],
        crate_fee=calc["crate_fee"],
        total=calc["total"],
        status="pending",
        items_json=calc["items_snapshot"],
    )

    # Atomically deduct stock using conditional SQL UPDATE to prevent concurrent oversell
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
    invalidate_catalog_cache()

    payment_url = create_payment_url_for_order(order, request) if is_vnpay else None
    vietqr = build_vietqr_info(order.order_code, order.total, db=db) if order.payment_method == "bank" else None

    # Send email immediately for COD & VietQR; VNPay sends email once payment confirms `paid`
    if not is_vnpay:
        bg_factory = sessionmaker(bind=db.get_bind(), autoflush=False, autocommit=False)
        background_tasks.add_task(
            dispatch_order_email_task,
            order.order_code,
            resolve_public_base_url(request),
            "order_created",
            bg_factory,
        )

    return {
        "order_code": order.order_code,
        "status": order.status,
        "status_label": STATUS_LABELS.get(order.status, order.status),
        "payment_status": order.payment_status,
        "payment_status_label": PAYMENT_STATUS_LABELS.get(order.payment_status, order.payment_status),
        "payment_ref": order.payment_ref,
        "payment_url": payment_url,
        "vietqr": vietqr,
        "email_status": order.email_status,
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

    vietqr = (
        build_vietqr_info(order.order_code, order.total, db=db)
        if order.payment_method == "bank" and order.payment_status != "paid" and order.status != "cancelled"
        else None
    )

    return {
        "order_code": order.order_code,
        "status": order.status,
        "status_label": STATUS_LABELS.get(order.status, order.status),
        "payment_method": order.payment_method,
        "payment_status": order.payment_status,
        "payment_status_label": PAYMENT_STATUS_LABELS.get(order.payment_status, order.payment_status),
        "payment_ref": order.payment_ref,
        "email_status": order.email_status,
        "vietqr": vietqr,
        "can_retry_vnpay": (
            order.payment_method == "vnpay"
            and order.payment_status in ("failed", "pending_online")
            and order.status != "cancelled"
        ),
        "created_at": order.created_at.isoformat(),
        "updated_at": order.updated_at.isoformat(),
        "customer_name": order.customer_name,
        "customer_phone_masked": mask_phone(order.customer_phone),
        "address_masked": mask_address(order.address, order.city),
        "shipping_method": order.shipping_method,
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
