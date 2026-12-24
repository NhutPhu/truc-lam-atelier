"""Voucher validation, server-authoritative order creation (VNPay/VietQR/COD + Email), and order tracking."""
from __future__ import annotations

import hmac
import random
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from backend.auth import optional_customer
from backend.database import get_db
from backend.models import Order, Product, Voucher
from backend.rate_limit import RateLimiter, client_ip
from backend.routers.catalog import invalidate_catalog_cache
from backend.routers.payments import create_payment_url_for_order, resolve_public_base_url
from backend.schemas import OrderCancelRequest, OrderCreateRequest, OrderRefundRequest, VoucherValidateRequest
from backend.services.mailer import PAYMENT_STATUS_LABELS, REFUND_STATUS_LABELS, dispatch_order_email_task
from backend.services.pricing import calculate_order_totals, evaluate_voucher_totals
from backend.services.vietqr import build_vietqr_info
from backend.services.vnpay import make_txn_ref

router = APIRouter(prefix="/api", tags=["Orders"])
order_rate_limiter = RateLimiter(max_requests=10, window_seconds=60)
track_rate_limiter = RateLimiter(max_requests=20, window_seconds=60)
cancel_rate_limiter = RateLimiter(max_requests=10, window_seconds=60)
REFUND_WINDOW_DAYS = 7

STATUS_LABELS = {
    "pending": "Chờ xác nhận",
    "crafting": "Kiểm hàng và đóng gói 3 lớp",
    "shipping": "Đang vận chuyển",
    "completed": "Hoàn tất",
    "cancelled": "Đã hủy",
}


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def can_cancel_order(order: Order) -> bool:
    return order.status in ("pending", "crafting")


def can_request_refund_7d(order: Order) -> bool:
    if order.status != "completed" or order.payment_status != "paid":
        return False
    if order.refund_status not in ("none", "rejected"):
        return False
    ref_time = _as_utc(order.completed_at) or _as_utc(order.updated_at) or _as_utc(order.created_at)
    if ref_time is None:
        return False
    return (datetime.now(timezone.utc) - ref_time) <= timedelta(days=REFUND_WINDOW_DAYS)


def _verify_order_owner_or_phone(
    order: Order,
    user_claims: dict | None,
    provided_phone: str | None,
) -> None:
    if user_claims and order.user_id is not None and int(user_claims["uid"]) == int(order.user_id):
        return
    cleaned_input = "".join(ch for ch in (provided_phone or "").strip() if ch not in " .-")
    cleaned_order = "".join(ch for ch in (order.customer_phone or "").strip() if ch not in " .-")
    if cleaned_input and cleaned_order and hmac.compare_digest(
        cleaned_input.encode("utf-8"), cleaned_order.encode("utf-8")
    ):
        return
    raise HTTPException(
        status_code=403,
        detail="Bạn không có quyền thao tác đơn hàng này. Vui lòng đăng nhập đúng tài khoản đặt hàng hoặc nhập khớp số điện thoại nhận hàng.",
    )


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
        "cancel_reason": order.cancel_reason,
        "refund_status": order.refund_status,
        "refund_status_label": REFUND_STATUS_LABELS.get(order.refund_status, order.refund_status),
        "refund_amount": order.refund_amount,
        "refund_reason": order.refund_reason,
        "refund_ref": order.refund_ref,
        "refund_note": order.refund_note,
        "can_cancel": can_cancel_order(order),
        "can_request_refund": can_request_refund_7d(order),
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


@router.post("/orders/{order_code}/cancel")
def cancel_order(
    order_code: str,
    payload: OrderCancelRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    user_claims: dict | None = Depends(optional_customer),
    db: Session = Depends(get_db),
):
    """Customer self-cancellation for pending/crafting orders with atomic stock restoration."""
    cancel_rate_limiter.check(client_ip(request))
    clean_code = order_code.strip().upper()
    order = db.get(Order, clean_code)
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")

    _verify_order_owner_or_phone(order, user_claims, payload.customer_phone)

    if order.status == "cancelled":
        raise HTTPException(status_code=400, detail="Đơn hàng này đã được hủy trước đó.")
    if not can_cancel_order(order):
        raise HTTPException(
            status_code=400,
            detail="Đơn hàng đang giao hoặc đã hoàn tất nên không thể tự hủy. Với đơn đã giao trong 7 ngày, bạn có thể gửi yêu cầu hoàn tiền.",
        )

    is_paid = order.payment_status == "paid"
    if is_paid and payload.refund_bank_info is None:
        raise HTTPException(
            status_code=400,
            detail="Đơn hàng đã thanh toán cần cung cấp thông tin ngân hàng (mã ngân hàng, số tài khoản, tên chủ tài khoản) để Nếp Tre đối soát hoàn tiền.",
        )

    now = datetime.now(timezone.utc)
    update_vals: dict = {
        "status": "cancelled",
        "cancel_reason": payload.reason,
        "cancelled_at": now,
    }
    if is_paid and payload.refund_bank_info is not None:
        update_vals.update(
            {
                "payment_status": "refund_pending",
                "refund_status": "pending",
                "refund_amount": order.total,
                "refund_reason": payload.reason,
                "refund_bank_info": payload.refund_bank_info.model_dump(),
            }
        )

    # Atomic conditional status guard prevents concurrent double-stock restoration
    res = db.execute(
        update(Order)
        .where(Order.order_code == order.order_code, Order.status.in_(("pending", "crafting")))
        .values(**update_vals)
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Trạng thái đơn hàng vừa thay đổi, không thể hủy.")

    qty_by_product: dict[str, int] = {}
    for item in order.items_json or []:
        pid = item.get("product_id")
        if pid:
            qty_by_product[pid] = qty_by_product.get(pid, 0) + int(item.get("qty", 0))
    for pid, qty in qty_by_product.items():
        db.execute(update(Product).where(Product.id == pid).values(stock=Product.stock + qty))

    db.commit()
    db.refresh(order)
    invalidate_catalog_cache()

    email_event = "refund_pending" if is_paid else "order_cancelled"
    bg_factory = sessionmaker(bind=db.get_bind(), autoflush=False, autocommit=False)
    background_tasks.add_task(
        dispatch_order_email_task,
        order.order_code,
        resolve_public_base_url(request),
        email_event,
        bg_factory,
    )

    return {
        "order_code": order.order_code,
        "status": order.status,
        "status_label": STATUS_LABELS.get(order.status, order.status),
        "payment_status": order.payment_status,
        "payment_status_label": PAYMENT_STATUS_LABELS.get(order.payment_status, order.payment_status),
        "cancel_reason": order.cancel_reason,
        "refund_status": order.refund_status,
        "refund_status_label": REFUND_STATUS_LABELS.get(order.refund_status, order.refund_status),
        "refund_amount": order.refund_amount,
    }


@router.post("/orders/{order_code}/refund-request")
def request_order_refund(
    order_code: str,
    payload: OrderRefundRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    user_claims: dict | None = Depends(optional_customer),
    db: Session = Depends(get_db),
):
    """Customer 7-day return/refund request for completed paid orders (per Nếp Tre Section 9.6)."""
    cancel_rate_limiter.check(client_ip(request))
    clean_code = order_code.strip().upper()
    order = db.get(Order, clean_code)
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")

    _verify_order_owner_or_phone(order, user_claims, payload.customer_phone)

    if order.status != "completed":
        raise HTTPException(status_code=400, detail="Chỉ đơn hàng đã giao hoàn tất mới gửi được yêu cầu đổi trả và hoàn tiền trong 7 ngày.")
    if order.payment_status != "paid":
        raise HTTPException(status_code=400, detail="Đơn hàng này chưa ở trạng thái đã thanh toán.")
    if order.refund_status in ("requested", "pending", "refunded"):
        raise HTTPException(status_code=400, detail="Đơn hàng này đã có yêu cầu hoàn tiền đang xử lý hoặc đã hoàn tiền.")
    if not can_request_refund_7d(order):
        raise HTTPException(status_code=400, detail="Đơn hàng đã quá thời hạn đổi trả và hoàn tiền 7 ngày kể từ ngày giao hoàn tất.")

    res = db.execute(
        update(Order)
        .where(
            Order.order_code == order.order_code,
            Order.status == "completed",
            Order.payment_status == "paid",
            Order.refund_status.in_(("none", "rejected")),
        )
        .values(
            refund_status="requested",
            refund_amount=order.total,
            refund_reason=payload.reason,
            refund_bank_info=payload.refund_bank_info.model_dump(),
            refund_note=None,
        )
    )
    if res.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Không thể gửi yêu cầu hoàn tiền lúc này.")

    db.commit()
    db.refresh(order)

    bg_factory = sessionmaker(bind=db.get_bind(), autoflush=False, autocommit=False)
    background_tasks.add_task(
        dispatch_order_email_task,
        order.order_code,
        resolve_public_base_url(request),
        "refund_requested",
        bg_factory,
    )

    return {
        "order_code": order.order_code,
        "status": order.status,
        "refund_status": order.refund_status,
        "refund_status_label": REFUND_STATUS_LABELS.get(order.refund_status, order.refund_status),
        "refund_amount": order.refund_amount,
        "refund_reason": order.refund_reason,
    }
