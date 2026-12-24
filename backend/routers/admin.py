"""Admin authentication, stats, orders, products CRUD, chat logs, and runtime AI settings."""
from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone
from typing import Callable
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import update
from sqlalchemy.orm import Session

from backend.auth import (
    ADMIN_DEVICE_COOKIE,
    ADMIN_DEVICE_TTL_SECONDS,
    TOKEN_TTL_SECONDS,
    create_admin_device_cookie,
    create_admin_token,
    is_admin_device_gate_active,
    is_request_admin_device_authorized,
    require_admin,
    verify_admin_credentials,
    verify_admin_device_key,
)
from backend.config import get_settings
from backend.database import get_db
from backend.models import AppSetting, Category, ChatLog, Order, Product
from backend.rate_limit import RateLimiter, client_ip
from backend.routers.catalog import invalidate_catalog_cache
from backend.routers.orders import STATUS_LABELS, is_unpaid_vnpay_draft, release_expired_vnpay_orders
from backend.routers.payments import resolve_public_base_url
from backend.schemas import (
    AISettingsUpdateRequest,
    AdminLoginRequest,
    AdminOrderPaymentUpdateRequest,
    AdminProductCreateRequest,
    AdminProductUpdateRequest,
    AdminRefundActionRequest,
    OrderStatusUpdateRequest,
    PaymentSettingsUpdateRequest,
)
from backend.services.mailer import PAYMENT_STATUS_LABELS, REFUND_STATUS_LABELS, order_to_email_dict, send_order_email
from backend.services.vietqr import build_refund_vietqr_url, build_vietqr_info, get_runtime_vietqr_settings
from backend.services.pricing import normalize_vi, serialize_product

router = APIRouter(prefix="/api/admin", tags=["Admin"])

TRYCLOUDFLARE_HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.trycloudflare\.com\Z")
login_rate_limiter = RateLimiter(max_requests=8, window_seconds=60)
_reindex_callback: Callable[..., dict | None] | None = None


def set_reindex_callback(fn: Callable[..., dict | None] | None) -> None:
    global _reindex_callback
    _reindex_callback = fn


def _trigger_reindex(db: Session, reset_breaker: bool = False) -> dict | None:
    if _reindex_callback is not None:
        try:
            return _reindex_callback(db, reset_breaker=reset_breaker)
        except Exception as exc:
            return {"reindex_ok": False, "error": str(exc)}
    return None


def validate_ollama_url(raw_url: str) -> str:
    """Strict SSRF whitelist: allow empty, http://localhost|127.0.0.1:*, or https://*.trycloudflare.com."""
    url = (raw_url or "").strip().rstrip("/")
    if not url:
        return ""
    parsed = urlparse(url)
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise HTTPException(status_code=400, detail="URL Ollama không hợp lệ.")
    if parsed.path not in ("", "/"):
        raise HTTPException(status_code=400, detail="URL Ollama không cần đường dẫn con (chỉ nhập gốc domain/port).")

    host = (parsed.hostname or "").lower()
    if parsed.scheme == "http" and host in ("localhost", "127.0.0.1"):
        return url
    if parsed.scheme == "https" and TRYCLOUDFLARE_HOST_RE.match(host):
        return url

    raise HTTPException(
        status_code=400,
        detail="Chỉ chấp nhận http://127.0.0.1:<port>, http://localhost:<port> hoặc https://<subdomain>.trycloudflare.com để chống SSRF.",
    )


def validate_image_path(image: str) -> str:
    clean = (image or "").strip()
    if clean.startswith("assets/images/") and ".." not in clean:
        return clean
    if clean.startswith("https://") and len(clean) > 12:
        return clean
    raise HTTPException(
        status_code=400,
        detail="Ảnh sản phẩm phải chọn từ bộ ảnh có sẵn (assets/images/...) hoặc URL https:// hợp lệ.",
    )


def slugify_product_id(name: str) -> str:
    base = normalize_vi(name)
    slug = re.sub(r"[^a-z0-9]+", "-", base).strip("-")
    return slug[:64] or "tac-pham-tre"


def get_runtime_ai_settings(db: Session) -> dict[str, str]:
    settings = get_settings()
    stored_url = db.get(AppSetting, "ollama_base_url")
    stored_provider = db.get(AppSetting, "llm_provider")
    return {
        "ollama_base_url": stored_url.value if stored_url is not None else settings.OLLAMA_BASE_URL,
        "llm_provider": stored_provider.value if stored_provider is not None else settings.LLM_PROVIDER,
        "ollama_chat_model": settings.OLLAMA_CHAT_MODEL,
        "ollama_embed_model": settings.OLLAMA_EMBED_MODEL,
        "groq_configured": "true" if bool(settings.GROQ_API_KEY) else "false",
    }


@router.get("/device-auth", include_in_schema=False)
def admin_device_auth(request: Request, key: str = Query(default="")):
    """One-time secret activation link that binds an HttpOnly signed device cookie to the Admin's browser."""
    login_rate_limiter.check(client_ip(request))
    if not is_admin_device_gate_active() or not verify_admin_device_key(key):
        raise HTTPException(status_code=404, detail="Không tìm thấy trang yêu cầu.")

    is_https = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower() == "https"
    )
    resp = RedirectResponse(url="/admin.html", status_code=302)
    resp.headers["Cache-Control"] = "no-store"
    resp.set_cookie(
        key=ADMIN_DEVICE_COOKIE,
        value=create_admin_device_cookie(),
        max_age=ADMIN_DEVICE_TTL_SECONDS,
        path="/",
        httponly=True,
        secure=is_https,
        samesite="strict",
    )
    return resp


@router.post("/device-revoke")
def admin_device_revoke(request: Request, response: Response):
    """Immediately revoke Admin device authorization cookie from the current browser."""
    if not is_request_admin_device_authorized(request):
        raise HTTPException(status_code=404, detail="Không tìm thấy trang yêu cầu.")
    response.delete_cookie(key=ADMIN_DEVICE_COOKIE, path="/")
    return {"revoked": True}


@router.post("/login")
def admin_login(payload: AdminLoginRequest, request: Request):
    login_rate_limiter.check(client_ip(request))
    if not is_request_admin_device_authorized(request):
        raise HTTPException(status_code=404, detail="Không tìm thấy trang yêu cầu.")
    if not verify_admin_credentials(payload.username, payload.password):
        raise HTTPException(status_code=401, detail="Sai tài khoản hoặc mật khẩu quản trị.")
    return {
        "token": create_admin_token(username="admin"),
        "token_type": "bearer",
        "expires_in": TOKEN_TTL_SECONDS,
        "username": "admin",
    }


@router.get("/stats")
def admin_stats(_admin: str = Depends(require_admin), db: Session = Depends(get_db)):
    release_expired_vnpay_orders(db)
    orders = [o for o in db.query(Order).all() if not is_unpaid_vnpay_draft(o)]
    products = db.query(Product).all()
    chats = db.query(ChatLog).all()

    revenue = sum(
        o.total
        for o in orders
        if o.status != "cancelled"
        and o.payment_status not in ("pending_online", "failed", "refund_pending", "refunded")
        and o.refund_status not in ("requested", "refunded")
    )
    pending_refunds = sum(1 for o in orders if o.refund_status in ("pending", "requested"))
    fund_2pct_eligible = int(
        round(
            sum(
                o.total
                for o in orders
                if o.status == "completed"
                and o.payment_status == "paid"
                and o.refund_status not in ("pending", "requested", "refunded")
            )
            * 0.02
        )
    )
    status_counts = Counter(o.status for o in orders)
    provider_counts = Counter(c.provider_used for c in chats)

    rec_counter: Counter[str] = Counter()
    for log in chats:
        for pid in log.recommended_product_ids_json or []:
            rec_counter[pid] += 1

    prod_names = {p.id: p.name for p in products}
    top_recommended = [
        {"product_id": pid, "name": prod_names.get(pid, pid), "count": cnt}
        for pid, cnt in rec_counter.most_common(5)
    ]

    return {
        "total_orders": len(orders),
        "total_revenue": revenue,
        "pending_refunds": pending_refunds,
        "fund_2pct_eligible": fund_2pct_eligible,
        "active_products": sum(1 for p in products if p.is_active),
        "total_products": len(products),
        "low_stock_products": sum(1 for p in products if p.is_active and p.stock <= 3),
        "total_chats": len(chats),
        "order_status_counts": dict(status_counts),
        "chat_provider_counts": dict(provider_counts),
        "top_recommended_products": top_recommended,
    }


@router.get("/orders")
def admin_list_orders(
    status: str | None = Query(default=None),
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    release_expired_vnpay_orders(db)
    q = db.query(Order).order_by(Order.created_at.desc())
    if status == "verify_payment":
        q = q.filter(
            Order.status != "cancelled",
            Order.payment_method == "bank",
            Order.payment_status.in_(("verifying", "unpaid")),
        )
    elif status == "refund_queue":
        q = q.filter(Order.refund_status.in_(("pending", "requested")))
    elif status and status != "all":
        q = q.filter(Order.status == status)
    orders = [o for o in q.all() if not is_unpaid_vnpay_draft(o)]

    def _priority_sort_key(o: Order) -> tuple[int, float]:
        ts = o.created_at.timestamp() if o.created_at else 0.0
        # 0: Customer reported VietQR transfer -> top priority, earliest created first (FIFO)
        if o.status != "cancelled" and o.payment_status == "verifying":
            return (0, ts)
        # 1: Pending VietQR awaiting transfer -> next priority, earliest created first (FIFO)
        if o.status == "pending" and o.payment_method == "bank" and o.payment_status == "unpaid":
            return (1, ts)
        # 2: Remaining orders -> newest first
        return (2, -ts)

    orders.sort(key=_priority_sort_key)

    def _refund_qr(o: Order) -> str | None:
        info = o.refund_bank_info
        if isinstance(info, dict) and info.get("bank_id") and info.get("account_no"):
            return build_refund_vietqr_url(
                bank_id=str(info["bank_id"]),
                account_no=str(info["account_no"]),
                account_name=str(info.get("account_name") or o.customer_name),
                amount_vnd=int(o.refund_amount or o.total),
                order_code=o.order_code,
            )
        return None

    return {
        "orders": [
            {
                "order_code": o.order_code,
                "customer_name": o.customer_name,
                "customer_phone": o.customer_phone,
                "customer_email": o.customer_email,
                "city": o.city,
                "address": o.address,
                "note": o.note,
                "shipping_method": o.shipping_method,
                "payment_method": o.payment_method,
                "payment_status": o.payment_status,
                "payment_status_label": PAYMENT_STATUS_LABELS.get(o.payment_status, o.payment_status),
                "payment_ref": o.payment_ref,
                "email_status": o.email_status,
                "email_error": o.email_error,
                "cancel_reason": o.cancel_reason,
                "refund_status": o.refund_status,
                "refund_status_label": REFUND_STATUS_LABELS.get(o.refund_status, o.refund_status),
                "refund_amount": o.refund_amount,
                "refund_reason": o.refund_reason,
                "refund_bank_info": o.refund_bank_info,
                "refund_qr_url": _refund_qr(o),
                "refund_ref": o.refund_ref,
                "refund_note": o.refund_note,
                "voucher_code": o.voucher_code,
                "subtotal": o.subtotal,
                "discount": o.discount,
                "standard_fee": o.standard_fee,
                "crate_fee": o.crate_fee,
                "total": o.total,
                "status": o.status,
                "status_label": STATUS_LABELS.get(o.status, o.status),
                "items": o.items_json,
                "created_at": o.created_at.isoformat(),
                "updated_at": o.updated_at.isoformat(),
            }
            for o in orders
        ]
    }


@router.patch("/orders/{order_code}")
def admin_update_order_status(
    order_code: str,
    payload: OrderStatusUpdateRequest,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    order = db.get(Order, order_code.strip().upper())
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")

    old_status = order.status
    new_status = payload.status
    if old_status == new_status:
        return {
            "order_code": order.order_code,
            "status": order.status,
            "status_label": STATUS_LABELS.get(order.status, order.status),
            "updated_at": order.updated_at.isoformat(),
        }

    # Aggregate item quantities per product for atomic stock updates
    qty_by_product: dict[str, int] = {}
    for item in order.items_json or []:
        pid = item.get("product_id")
        if pid:
            qty_by_product[pid] = qty_by_product.get(pid, 0) + int(item.get("qty", 0))

    # Conditional status guard prevents concurrent double-refund / double-deduct (C2)
    status_values: dict = {"status": new_status}
    now = datetime.now(timezone.utc)
    if new_status == "completed":
        if order.completed_at is None:
            status_values["completed_at"] = now
        if order.payment_method == "cod" and order.payment_status == "unpaid":
            status_values["payment_status"] = "paid"
            status_values["paid_at"] = now
            status_values["payment_ref"] = order.payment_ref or "COD-COLLECTED"
    if old_status != "cancelled" and new_status == "cancelled":
        status_values["cancelled_at"] = now
        if order.payment_status == "paid":
            status_values["payment_status"] = "refund_pending"
            status_values["refund_status"] = "pending"
            status_values["refund_amount"] = order.total

    status_res = db.execute(
        update(Order)
        .where(Order.order_code == order.order_code, Order.status == old_status)
        .values(**status_values)
    )
    if status_res.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=409, detail="Trạng thái đơn hàng vừa được cập nhật bởi thao tác khác.")

    if old_status != "cancelled" and new_status == "cancelled":
        for pid, qty in qty_by_product.items():
            db.execute(update(Product).where(Product.id == pid).values(stock=Product.stock + qty))
    elif old_status == "cancelled" and new_status != "cancelled":
        for pid, qty in qty_by_product.items():
            deduct_res = db.execute(
                update(Product)
                .where(Product.id == pid, Product.stock >= qty)
                .values(stock=Product.stock - qty)
            )
            if deduct_res.rowcount != 1:
                db.rollback()
                prod = db.get(Product, pid)
                pname = prod.name if prod else pid
                raise HTTPException(
                    status_code=400,
                    detail=f'Không thể kích hoạt lại đơn: tác phẩm "{pname}" không đủ tồn kho (cần {qty}).',
                )

    db.commit()
    db.refresh(order)
    invalidate_catalog_cache()

    return {
        "order_code": order.order_code,
        "status": order.status,
        "status_label": STATUS_LABELS.get(order.status, order.status),
        "updated_at": order.updated_at.isoformat(),
    }


@router.patch("/orders/{order_code}/payment")
def admin_update_order_payment(
    order_code: str,
    payload: AdminOrderPaymentUpdateRequest,
    request: Request,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    order = db.get(Order, order_code.strip().upper())
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
    if order.status == "cancelled" and payload.payment_status == "paid":
        raise HTTPException(status_code=400, detail="Không thể xác nhận đã thu tiền cho đơn hàng đã hủy.")

    order.payment_status = payload.payment_status
    if payload.payment_status == "paid":
        order.paid_at = datetime.now(timezone.utc)
        order.payment_ref = (payload.payment_ref or order.payment_ref or "ADMIN-CONFIRMED")[:80]
        if order.status == "pending":
            order.status = "crafting"
    elif payload.payment_ref is not None:
        order.payment_ref = payload.payment_ref[:80]
    db.commit()
    db.refresh(order)
    invalidate_catalog_cache()

    email_result = None
    if payload.send_email and payload.payment_status == "paid":
        email_result = send_order_email(
            order_to_email_dict(order),
            resolve_public_base_url(request),
            event_type="payment_confirmed",
            db=db,
        )
        order.email_status = email_result["status"]
        order.email_error = email_result["error"]
        if email_result["status"] == "sent":
            order.email_sent_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(order)

    return {
        "order_code": order.order_code,
        "payment_status": order.payment_status,
        "payment_status_label": PAYMENT_STATUS_LABELS.get(order.payment_status, order.payment_status),
        "payment_ref": order.payment_ref,
        "email_status": order.email_status,
        "email_error": order.email_error,
    }


@router.post("/orders/{order_code}/resend-email")
def admin_resend_order_email(
    order_code: str,
    request: Request,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    order = db.get(Order, order_code.strip().upper())
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")

    event_type = "payment_confirmed" if order.payment_status == "paid" else "order_created"
    email_result = send_order_email(
        order_to_email_dict(order),
        resolve_public_base_url(request),
        event_type=event_type,
        db=db,
    )
    order.email_status = email_result["status"]
    order.email_error = email_result["error"]
    if email_result["status"] == "sent":
        order.email_sent_at = datetime.now(timezone.utc)
    db.commit()

    return {
        "order_code": order.order_code,
        "email_status": order.email_status,
        "email_provider": email_result["provider"],
        "email_error": order.email_error,
    }


@router.post("/orders/{order_code}/refund")
def admin_process_order_refund(
    order_code: str,
    payload: AdminRefundActionRequest,
    request: Request,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Admin approves (marks refunded + sends receipt email) or rejects a 7-day refund request."""
    order = db.get(Order, order_code.strip().upper())
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")

    now = datetime.now(timezone.utc)
    if payload.action == "approve":
        can_approve = (
            order.refund_status in ("pending", "requested")
            or (order.status == "cancelled" and order.payment_status in ("paid", "refund_pending"))
        )
        if not can_approve:
            raise HTTPException(status_code=400, detail="Đơn hàng này không ở trạng thái chờ hoàn tiền.")

        order.payment_status = "refunded"
        order.refund_status = "refunded"
        order.refund_amount = int(order.refund_amount or order.total)
        order.refund_ref = (payload.refund_ref or order.refund_ref or "REFUND-CONFIRMED").strip()[:80]
        order.refund_note = (payload.refund_note or "").strip()[:400] or None
        order.refunded_at = now
        db.commit()
        db.refresh(order)

        email_event = "refund_completed"
    else:
        if order.refund_status != "requested":
            raise HTTPException(
                status_code=400,
                detail="Chỉ có thể từ chối yêu cầu hoàn tiền đổi trả 7 ngày. Đơn đã thanh toán bị hủy trước khi giao bắt buộc phải hoàn tiền.",
            )
        note_clean = (payload.refund_note or "").strip()
        if len(note_clean) < 5:
            raise HTTPException(status_code=400, detail="Vui lòng ghi rõ lý do từ chối yêu cầu hoàn tiền (tối thiểu 5 ký tự).")
        order.refund_status = "rejected"
        order.refund_note = note_clean[:400]
        db.commit()
        db.refresh(order)

        email_event = "refund_rejected"

    if payload.send_email:
        email_result = send_order_email(
            order_to_email_dict(order),
            resolve_public_base_url(request),
            event_type=email_event,
            db=db,
        )
        order.email_status = email_result["status"]
        order.email_error = email_result["error"]
        if email_result["status"] == "sent":
            order.email_sent_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(order)

    return {
        "order_code": order.order_code,
        "status": order.status,
        "payment_status": order.payment_status,
        "payment_status_label": PAYMENT_STATUS_LABELS.get(order.payment_status, order.payment_status),
        "refund_status": order.refund_status,
        "refund_status_label": REFUND_STATUS_LABELS.get(order.refund_status, order.refund_status),
        "refund_amount": order.refund_amount,
        "refund_ref": order.refund_ref,
        "refund_note": order.refund_note,
        "email_status": order.email_status,
        "email_error": order.email_error,
    }


@router.get("/products")
def admin_list_products(_admin: str = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(Product).order_by(Product.is_active.desc(), Product.created_at.desc()).all()
    return {"products": [serialize_product(p) for p in rows]}


@router.post("/products", status_code=201)
def admin_create_product(
    payload: AdminProductCreateRequest,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if not db.get(Category, payload.category_slug):
        raise HTTPException(status_code=400, detail=f"Danh mục '{payload.category_slug}' không tồn tại.")

    sku_clean = payload.sku.strip().upper()
    if db.query(Product).filter(Product.sku == sku_clean).first():
        raise HTTPException(status_code=400, detail=f"Mã SKU '{sku_clean}' đã tồn tại.")

    pid = slugify_product_id(payload.id or payload.name)
    base_pid = pid
    suffix = 2
    while db.get(Product, pid):
        pid = f"{base_pid}-{suffix}"
        suffix += 1

    img = validate_image_path(payload.image)
    dims = payload.dimensions.strip() or "Tiêu chuẩn thủ công"

    prod = Product(
        id=pid,
        sku=sku_clean,
        name=payload.name.strip(),
        category_slug=payload.category_slug,
        base_price=payload.base_price,
        badge=payload.badge.strip() if payload.badge else None,
        is_featured=payload.is_featured,
        is_active=True,
        stock=payload.stock,
        rating=5.0,
        review_count=1,
        short_desc=payload.short_desc.strip() or f"Tác phẩm thủ công {payload.name.strip()} từ tre già hun khói tự nhiên.",
        story="Chế tác thủ công theo lô nhỏ tại xưởng TRÚC LÂM Atelier từ tre già 5 năm tuổi hun khói rơm nếp tự nhiên.",
        artisan="Nghệ nhân Xưởng Phú Vinh",
        village="Làng nghề Phú Vinh, Hà Nội",
        craft_hours=24,
        material="Tre già hun khói tự nhiên hoàn thiện dầu lanh hữu cơ",
        dimensions=dims,
        weight="1.8 kg",
        care="Dùng chổi lông mềm phủi bụi định kỳ. Tránh ẩm ướt trực tiếp.",
        image=img,
        gallery_json=[img, "assets/images/lookbook-living.jpg", "assets/images/craft-artisan.jpg"],
        finishes_json=["hun-mat-ong", "tu-nhien", "hun-nau-tram"],
        sizes_json=[{"label": f"Tiêu chuẩn ({dims})", "priceDelta": 0, "dimensions": dims}],
        spaces_json=payload.spaces or ["phong-khach", "qua-tang"],
    )
    db.add(prod)
    db.commit()
    db.refresh(prod)
    invalidate_catalog_cache()
    _trigger_reindex(db)
    return serialize_product(prod)


@router.patch("/products/{product_id}")
def admin_update_product(
    product_id: str,
    payload: AdminProductUpdateRequest,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    prod = db.get(Product, product_id)
    if not prod:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác phẩm.")

    data = payload.model_dump(exclude_unset=True)
    if "image" in data and data["image"] is not None:
        prod.image = validate_image_path(data["image"])
    if "name" in data and data["name"] is not None:
        prod.name = data["name"].strip()
    if "base_price" in data and data["base_price"] is not None:
        prod.base_price = data["base_price"]
    if "stock" in data and data["stock"] is not None:
        prod.stock = data["stock"]
    if "badge" in data:
        prod.badge = data["badge"].strip() if data["badge"] else None
    if "is_featured" in data and data["is_featured"] is not None:
        prod.is_featured = data["is_featured"]
    if "is_active" in data and data["is_active"] is not None:
        prod.is_active = data["is_active"]
    if "short_desc" in data and data["short_desc"] is not None:
        prod.short_desc = data["short_desc"].strip()
    if "dimensions" in data and data["dimensions"] is not None:
        prod.dimensions = data["dimensions"].strip()
    if "spaces" in data and data["spaces"] is not None:
        prod.spaces_json = data["spaces"]

    db.commit()
    db.refresh(prod)
    invalidate_catalog_cache()
    _trigger_reindex(db)
    return serialize_product(prod)


@router.delete("/products/{product_id}")
def admin_soft_delete_product(
    product_id: str,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    prod = db.get(Product, product_id)
    if not prod:
        raise HTTPException(status_code=404, detail="Không tìm thấy tác phẩm.")
    prod.is_active = False
    db.commit()
    invalidate_catalog_cache()
    _trigger_reindex(db)
    return {"status": "deleted", "product_id": product_id}


@router.get("/chat-logs")
def admin_chat_logs(
    limit: int = Query(default=30, ge=1, le=100),
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = db.query(ChatLog).order_by(ChatLog.created_at.desc()).limit(limit).all()
    return {
        "logs": [
            {
                "id": r.id,
                "session_id": r.session_id,
                "user_message": r.user_message,
                "assistant_reply": r.assistant_reply,
                "recommended_product_ids": r.recommended_product_ids_json or [],
                "retrieved_sources": r.retrieved_sources_json or [],
                "provider_used": r.provider_used,
                "retrieval_mode": r.retrieval_mode,
                "latency_ms": r.latency_ms,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.get("/ai-settings")
def admin_get_ai_settings(_admin: str = Depends(require_admin), db: Session = Depends(get_db)):
    return get_runtime_ai_settings(db)


@router.patch("/ai-settings")
def admin_update_ai_settings(
    payload: AISettingsUpdateRequest,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    clean_url = validate_ollama_url(payload.ollama_base_url)
    prev_url = get_runtime_ai_settings(db)["ollama_base_url"]

    for k, v in [("ollama_base_url", clean_url), ("llm_provider", payload.llm_provider)]:
        existing = db.get(AppSetting, k)
        if existing:
            existing.value = v
        else:
            db.add(AppSetting(key=k, value=v))
    db.commit()
    rag_status = _trigger_reindex(db, reset_breaker=(clean_url != prev_url or payload.llm_provider == "ollama"))
    result = get_runtime_ai_settings(db)
    if rag_status is not None:
        result["rag_status"] = rag_status
    return result


@router.get("/payment-settings")
def admin_get_payment_settings(_admin: str = Depends(require_admin), db: Session = Depends(get_db)):
    cfg = get_runtime_vietqr_settings(db)
    preview = build_vietqr_info("TEST-TRUCLAM", 10000, db=db)
    return {**cfg, "preview_qr_url": preview["qr_url"]}


@router.patch("/payment-settings")
def admin_update_payment_settings(
    payload: PaymentSettingsUpdateRequest,
    _admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    updates = {
        "vietqr_bank_id": payload.bank_id,
        "vietqr_account_no": payload.account_no,
        "vietqr_account_name": payload.account_name,
        "vietqr_template": payload.template,
    }
    for k, v in updates.items():
        existing = db.get(AppSetting, k)
        if existing:
            existing.value = v
        else:
            db.add(AppSetting(key=k, value=v))
    db.commit()
    cfg = get_runtime_vietqr_settings(db)
    preview = build_vietqr_info("TEST-TRUCLAM", 10000, db=db)
    return {**cfg, "preview_qr_url": preview["qr_url"]}
