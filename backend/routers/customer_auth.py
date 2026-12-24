"""Customer registration, login, profile management, and personal order history routes."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.auth import (
    USER_TOKEN_TTL_SECONDS,
    create_user_token,
    hash_password,
    require_customer,
    verify_password,
)
from backend.database import get_db
from backend.models import Order, User
from backend.rate_limit import RateLimiter, client_ip
from backend.routers.orders import (
    STATUS_LABELS,
    can_cancel_order,
    can_request_refund_7d,
    is_unpaid_vnpay_draft,
    release_expired_vnpay_orders,
)
from backend.schemas import UserLoginRequest, UserProfileUpdateRequest, UserRegisterRequest
from backend.services.mailer import PAYMENT_STATUS_LABELS, REFUND_STATUS_LABELS

router = APIRouter(prefix="/api/auth", tags=["Customer Auth"])
auth_rate_limiter = RateLimiter(max_requests=12, window_seconds=60)

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "phone": user.phone,
        "role": user.role,
        "created_at": user.created_at.isoformat(),
    }


@router.post("/register", status_code=201)
def register_customer(
    payload: UserRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    auth_rate_limiter.check(client_ip(request))
    email_clean = payload.email.strip().lower()
    if not EMAIL_RE.match(email_clean):
        raise HTTPException(status_code=400, detail="Địa chỉ email không hợp lệ.")

    if db.query(User).filter(User.email == email_clean).first():
        raise HTTPException(status_code=400, detail="Email này đã được đăng ký tài khoản. Vui lòng đăng nhập.")

    phone_clean = "".join(ch for ch in payload.phone.strip() if ch not in " .-")
    user = User(
        full_name=payload.full_name.strip(),
        email=email_clean,
        phone=phone_clean,
        password_hash=hash_password(payload.password),
        role="customer",
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="Email này đã được đăng ký tài khoản. Vui lòng đăng nhập.")
    db.refresh(user)

    token = create_user_token(user.id, user.email)
    return {
        "token": token,
        "token_type": "bearer",
        "expires_in": USER_TOKEN_TTL_SECONDS,
        "user": _serialize_user(user),
    }


@router.post("/login")
def login_customer(
    payload: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    auth_rate_limiter.check(client_ip(request))
    email_clean = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email_clean).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Sai email hoặc mật khẩu đăng nhập.")

    token = create_user_token(user.id, user.email)
    return {
        "token": token,
        "token_type": "bearer",
        "expires_in": USER_TOKEN_TTL_SECONDS,
        "user": _serialize_user(user),
    }


@router.get("/me")
def get_me(claims: dict = Depends(require_customer), db: Session = Depends(get_db)):
    user = db.get(User, int(claims["uid"]))
    if not user:
        raise HTTPException(status_code=401, detail="Tài khoản không còn tồn tại.")
    return _serialize_user(user)


@router.patch("/me")
def update_me(
    payload: UserProfileUpdateRequest,
    claims: dict = Depends(require_customer),
    db: Session = Depends(get_db),
):
    user = db.get(User, int(claims["uid"]))
    if not user:
        raise HTTPException(status_code=401, detail="Tài khoản không còn tồn tại.")
    user.full_name = payload.full_name.strip()
    user.phone = "".join(ch for ch in payload.phone.strip() if ch not in " .-")
    db.commit()
    db.refresh(user)
    return _serialize_user(user)


@router.get("/my-orders")
def get_my_orders(claims: dict = Depends(require_customer), db: Session = Depends(get_db)):
    user = db.get(User, int(claims["uid"]))
    if not user:
        raise HTTPException(status_code=401, detail="Tài khoản không còn tồn tại.")

    release_expired_vnpay_orders(db)
    rows = [
        o
        for o in db.query(Order)
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
        if not is_unpaid_vnpay_draft(o)
    ]
    return {
        "orders": [
            {
                "order_code": o.order_code,
                "status": o.status,
                "status_label": STATUS_LABELS.get(o.status, o.status),
                "payment_method": o.payment_method,
                "payment_status": o.payment_status,
                "payment_status_label": PAYMENT_STATUS_LABELS.get(o.payment_status, o.payment_status),
                "payment_ref": o.payment_ref,
                "email_status": o.email_status,
                "cancel_reason": o.cancel_reason,
                "refund_status": o.refund_status,
                "refund_status_label": REFUND_STATUS_LABELS.get(o.refund_status, o.refund_status),
                "refund_amount": o.refund_amount,
                "refund_ref": o.refund_ref,
                "refund_note": o.refund_note,
                "can_cancel": can_cancel_order(o),
                "can_request_refund": can_request_refund_7d(o),
                "total": o.total,
                "items": o.items_json,
                "created_at": o.created_at.isoformat(),
            }
            for o in rows
        ]
    }
