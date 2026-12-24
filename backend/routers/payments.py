"""VNPay 2.1.0 Return/IPN/Retry callbacks, Sandbox Simulator, and Payment Config routes."""
from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import case, update
from sqlalchemy.orm import Session, sessionmaker

from backend.auth import optional_customer
from backend.config import get_settings
from backend.database import get_db
from backend.models import Order, Product
from backend.rate_limit import RateLimiter, client_ip
from backend.routers.catalog import invalidate_catalog_cache
from backend.schemas import SimulatorCompleteRequest
from backend.services.mailer import dispatch_order_email_task, is_email_configured
from backend.services.vietqr import get_runtime_vietqr_settings
from backend.services.vnpay import (
    build_signed_return_callback_url,
    build_simulator_url,
    build_vnpay_payment_url,
    extract_order_code,
    is_simulator_enabled,
    is_vnpay_live_configured,
    make_txn_ref,
    verify_simulator_token,
    verify_vnpay_signature,
)

router = APIRouter(prefix="/api/payments", tags=["Payments"])
retry_rate_limiter = RateLimiter(max_requests=10, window_seconds=60)


def resolve_public_base_url(request: Request) -> str:
    cfg = get_settings().PUBLIC_BASE_URL
    if cfg:
        return cfg
    return str(request.base_url).rstrip("/")


def create_payment_url_for_order(order: Order, request: Request) -> str:
    base_url = resolve_public_base_url(request)
    if is_vnpay_live_configured():
        return_url = f"{base_url}/api/payments/vnpay/return"
        return build_vnpay_payment_url(
            order_code=order.order_code,
            txn_ref=order.vnp_txn_ref or order.order_code,
            amount_vnd=order.total,
            client_ip=client_ip(request),
            return_url=return_url,
        )
    return build_simulator_url(base_url, order.order_code, order.vnp_txn_ref or order.order_code, order.total)


def _process_vnpay_callback(
    params: dict[str, str],
    db: Session,
    background_tasks: BackgroundTasks,
    public_base_url: str,
) -> dict:
    """Shared strict HMAC-SHA512 verification + atomic idempotent update for Return and IPN."""
    if not verify_vnpay_signature(params):
        return {"rsp_code": "97", "message": "Invalid Checksum", "order_code": "", "paid": False}

    txn_ref = params.get("vnp_TxnRef", "")
    order_code = extract_order_code(txn_ref)
    order = db.get(Order, order_code)
    if not order:
        return {"rsp_code": "01", "message": "Order not found", "order_code": order_code, "paid": False}

    try:
        vnp_amount = int(params.get("vnp_Amount", "0"))
    except ValueError:
        vnp_amount = -1
    if vnp_amount != int(order.total) * 100:
        return {"rsp_code": "04", "message": "Invalid amount", "order_code": order_code, "paid": False}

    resp_code = params.get("vnp_ResponseCode", "99")
    txn_status = params.get("vnp_TransactionStatus", resp_code)
    txn_no = params.get("vnp_TransactionNo", "") or txn_ref

    if order.status == "cancelled":
        if resp_code == "00" and txn_status == "00" and order.payment_status not in ("paid", "refund_pending", "refunded"):
            now = datetime.now(timezone.utc)
            res = db.execute(
                update(Order)
                .where(
                    Order.order_code == order.order_code,
                    Order.status == "cancelled",
                    Order.payment_status.notin_(("paid", "refund_pending", "refunded")),
                )
                .values(
                    payment_status="refund_pending",
                    payment_ref=txn_no[:80],
                    paid_at=now,
                    refund_status="pending",
                    refund_amount=order.total,
                    refund_reason="Giao dịch VNPay thành công sau khi đơn đã hủy (cần đối soát hoàn tiền).",
                )
            )
            db.commit()
            if res.rowcount == 1:
                bg_factory = sessionmaker(bind=db.get_bind(), autoflush=False, autocommit=False)
                background_tasks.add_task(
                    dispatch_order_email_task,
                    order.order_code,
                    public_base_url,
                    "refund_pending",
                    bg_factory,
                )
            return {
                "rsp_code": "02",
                "message": "Order already cancelled - flagged for refund",
                "order_code": order_code,
                "paid": False,
                "reason": "cancelled_late_paid",
            }
        return {"rsp_code": "02", "message": "Order already cancelled", "order_code": order_code, "paid": False, "reason": "cancelled"}

    if order.payment_status in ("paid", "refund_pending", "refunded"):
        return {"rsp_code": "02", "message": "Order already confirmed", "order_code": order_code, "paid": order.payment_status == "paid"}

    if resp_code == "00" and txn_status == "00":
        now = datetime.now(timezone.utc)
        res = db.execute(
            update(Order)
            .where(
                Order.order_code == order.order_code,
                Order.payment_status.notin_(("paid", "refund_pending", "refunded")),
                Order.status != "cancelled",
            )
            .values(
                payment_status="paid",
                payment_ref=txn_no[:80],
                paid_at=now,
                status=case((Order.status == "pending", "crafting"), else_=Order.status),
            )
        )
        db.commit()
        if res.rowcount == 1:
            bg_factory = sessionmaker(bind=db.get_bind(), autoflush=False, autocommit=False)
            background_tasks.add_task(
                dispatch_order_email_task,
                order.order_code,
                public_base_url,
                "payment_confirmed",
                bg_factory,
            )
            return {"rsp_code": "00", "message": "Confirm Success", "order_code": order_code, "paid": True}
        return {"rsp_code": "02", "message": "Order already confirmed", "order_code": order_code, "paid": True}

    # Payment failed or cancelled by customer — immediately cancel draft & restore stock (only for latest attempt)
    now = datetime.now(timezone.utc)
    fail_res = db.execute(
        update(Order)
        .where(
            Order.order_code == order.order_code,
            Order.vnp_txn_ref == txn_ref,
            Order.payment_status.notin_(("paid", "refund_pending", "refunded")),
            Order.status != "cancelled",
        )
        .values(
            status="cancelled",
            payment_status="failed",
            cancelled_at=now,
            cancel_reason=f"Khách hủy hoặc thanh toán VNPay không thành công (mã {resp_code})",
        )
    )
    if fail_res.rowcount == 1:
        from backend.routers.orders import clear_idempotency_for_order

        qty_by_product: dict[str, int] = {}
        for item in order.items_json or []:
            pid = item.get("product_id")
            if pid:
                qty_by_product[pid] = qty_by_product.get(pid, 0) + int(item.get("qty", 0))
        for pid, qty in qty_by_product.items():
            db.execute(update(Product).where(Product.id == pid).values(stock=Product.stock + qty))
        db.commit()
        invalidate_catalog_cache()
        clear_idempotency_for_order(order.order_code)
    else:
        db.commit()
    return {
        "rsp_code": "00",
        "message": "Confirm Failed Transaction",
        "order_code": order_code,
        "paid": False,
        "vnp_code": resp_code,
    }


@router.get("/config")
def get_payment_config(db: Session = Depends(get_db)):
    live = is_vnpay_live_configured()
    vq = get_runtime_vietqr_settings(db)
    return {
        "vnpay_configured": live,
        "vnpay_mode": "sandbox" if live else "simulator",
        "vietqr_bank_id": vq["vietqr_bank_id"],
        "vietqr_account_no": vq["vietqr_account_no"],
        "vietqr_account_name": vq["vietqr_account_name"],
        "vietqr_template": vq["vietqr_template"],
        "email_configured": is_email_configured(),
    }


@router.get("/vnpay/return")
def vnpay_return(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    params = dict(request.query_params)
    result = _process_vnpay_callback(params, db, background_tasks, resolve_public_base_url(request))
    code = result.get("order_code", "")

    if result["paid"]:
        qs = urlencode({"code": code, "status": "paid"})
        return RedirectResponse(url=f"/payment-result.html?{qs}", status_code=302)

    reason = result.get("reason") or (
        "invalid_signature" if result["rsp_code"] == "97"
        else "invalid_amount" if result["rsp_code"] == "04"
        else result.get("vnp_code", "99")
    )
    qs = urlencode({"code": code, "status": "failed", "reason": reason})
    return RedirectResponse(url=f"/payment-result.html?{qs}", status_code=302)


@router.get("/vnpay/ipn")
def vnpay_ipn(
    request: Request,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    params = dict(request.query_params)
    result = _process_vnpay_callback(params, db, background_tasks, resolve_public_base_url(request))
    return {"RspCode": result["rsp_code"], "Message": result["message"]}


@router.post("/vnpay/retry/{order_code}")
def retry_vnpay_payment(
    order_code: str,
    request: Request,
    customer_claims: dict | None = Depends(optional_customer),
    db: Session = Depends(get_db),
):
    from backend.routers.orders import release_expired_vnpay_orders

    retry_rate_limiter.check(client_ip(request))
    release_expired_vnpay_orders(db)
    clean_code = order_code.strip().upper()
    order = db.get(Order, clean_code)
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")
    if customer_claims and order.user_id is not None and int(customer_claims["uid"]) != int(order.user_id):
        raise HTTPException(status_code=403, detail="Bạn không có quyền thanh toán lại đơn hàng này.")
    if order.status == "cancelled":
        raise HTTPException(status_code=400, detail="Đơn hàng này đã bị hủy, không thể thanh toán lại.")
    if order.payment_method != "vnpay":
        raise HTTPException(status_code=400, detail="Đơn hàng này không dùng phương thức VNPay.")
    if order.payment_status == "paid":
        raise HTTPException(status_code=400, detail="Đơn hàng này đã được thanh toán.")

    # Atomic conditional update prevents overwriting concurrent paid/cancelled transitions
    new_txn_ref = make_txn_ref(order.order_code)
    res = db.execute(
        update(Order)
        .where(
            Order.order_code == order.order_code,
            Order.payment_method == "vnpay",
            Order.status != "cancelled",
            Order.payment_status.in_(("failed", "pending_online")),
        )
        .values(vnp_txn_ref=new_txn_ref, payment_status="pending_online")
    )
    db.commit()
    if res.rowcount != 1:
        raise HTTPException(status_code=400, detail="Đơn hàng không còn ở trạng thái cho phép thanh toán lại.")
    db.refresh(order)

    payment_url = create_payment_url_for_order(order, request)
    return {
        "order_code": order.order_code,
        "vnp_txn_ref": order.vnp_txn_ref,
        "payment_url": payment_url,
    }


@router.post("/simulator/complete")
def complete_simulator_payment(
    payload: SimulatorCompleteRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Only active when neither live VNPay credential is configured; signs a real HMAC-SHA512 return callback."""
    retry_rate_limiter.check(client_ip(request))
    if not is_simulator_enabled():
        raise HTTPException(status_code=403, detail="Cổng giả lập VNPay không khả dụng khi đã cấu hình khóa VNPay.")

    if not verify_simulator_token(payload.order_code, payload.txn_ref, payload.amount, payload.sig):
        raise HTTPException(status_code=400, detail="Chữ ký phiên giả lập không hợp lệ.")

    order = db.get(Order, payload.order_code.strip().upper())
    if not order:
        raise HTTPException(status_code=404, detail="Không tìm thấy đơn hàng.")

    code_map = {"success": "00", "cancel": "24", "insufficient": "51"}
    resp_code = code_map[payload.outcome]
    callback_url = build_signed_return_callback_url(
        base_url="",
        txn_ref=payload.txn_ref,
        amount_vnd=order.total,
        response_code=resp_code,
    )
    return {"redirect_url": callback_url}
