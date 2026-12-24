"""Pydantic v2 request and response schemas."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_RE = re.compile(r"^[^\s@\r\n]+@[^\s@\r\n]+\.[^\s@\r\n]+$")


class OrderItemInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    product_id: str = Field(..., min_length=1, max_length=80)
    size_label: str = Field(default="", max_length=120)
    finish_id: str = Field(default="", max_length=40)
    qty: int = Field(..., ge=1, le=99)


class VoucherValidateRequest(BaseModel):
    code: str = Field(..., max_length=40)
    subtotal: int = Field(..., ge=0)
    shipping_method: Literal["standard", "crate"] = "standard"


class OrderCreateRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    customer_name: str = Field(..., min_length=2, max_length=160)
    customer_phone: str = Field(..., min_length=8, max_length=32)
    customer_email: str = Field(..., min_length=5, max_length=160)
    city: str = Field(..., min_length=2, max_length=120)
    address: str = Field(..., min_length=5, max_length=400)
    note: str = Field(default="", max_length=500)
    shipping_method: Literal["standard", "crate"] = "standard"
    payment_method: Literal["cod", "bank", "vnpay", "card"] = "cod"
    voucher_code: str | None = Field(default=None, max_length=40)
    items: list[OrderItemInput] = Field(..., min_length=1, max_length=50)

    @field_validator("customer_phone")
    @classmethod
    def clean_phone(cls, v: str) -> str:
        cleaned = "".join(ch for ch in v.strip() if ch not in " .-")
        if len(cleaned) < 9:
            raise ValueError("Số điện thoại không hợp lệ.")
        return cleaned

    @field_validator("customer_email")
    @classmethod
    def clean_email(cls, v: str) -> str:
        if "\r" in v or "\n" in v:
            raise ValueError("Địa chỉ email không hợp lệ.")
        cleaned = v.strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Địa chỉ email không hợp lệ.")
        return cleaned


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=1200)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=500)
    history: list[ChatTurn] = Field(default_factory=list, max_length=12)
    session_id: str = Field(default="anonymous", max_length=64)

    @field_validator("message")
    @classmethod
    def strip_message(cls, v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("Tin nhắn không được để trống.")
        return s


class AdminLoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class OrderStatusUpdateRequest(BaseModel):
    status: Literal["pending", "crafting", "shipping", "completed", "cancelled"]


class AdminProductCreateRequest(BaseModel):
    id: str | None = Field(default=None, max_length=80)
    sku: str = Field(..., min_length=2, max_length=40)
    name: str = Field(..., min_length=2, max_length=200)
    category_slug: str = Field(..., min_length=2, max_length=64)
    base_price: int = Field(..., ge=10000, le=500000000)
    stock: int = Field(default=15, ge=0, le=9999)
    badge: str | None = Field(default=None, max_length=40)
    is_featured: bool = False
    short_desc: str = Field(default="", max_length=1000)
    dimensions: str = Field(default="Tiêu chuẩn thủ công", max_length=160)
    image: str = Field(default="assets/images/prod-den-van-may.jpg", max_length=500)
    spaces: list[str] = Field(default_factory=lambda: ["phong-khach", "qua-tang"])


class AdminProductUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    base_price: int | None = Field(default=None, ge=10000, le=500000000)
    stock: int | None = Field(default=None, ge=0, le=9999)
    badge: str | None = None
    is_featured: bool | None = None
    is_active: bool | None = None
    short_desc: str | None = Field(default=None, max_length=1000)
    dimensions: str | None = Field(default=None, max_length=160)
    image: str | None = Field(default=None, max_length=500)
    spaces: list[str] | None = None


class AISettingsUpdateRequest(BaseModel):
    ollama_base_url: str = Field(default="", max_length=300)
    llm_provider: Literal["auto", "ollama", "groq", "rag_only"] = "auto"


class UserRegisterRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=160)
    email: str = Field(..., min_length=5, max_length=160)
    phone: str = Field(default="", max_length=32)
    password: str = Field(..., min_length=6, max_length=128)


class UserLoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=160)
    password: str = Field(..., min_length=1, max_length=128)


class UserProfileUpdateRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=160)
    phone: str = Field(default="", max_length=32)


class AdminOrderPaymentUpdateRequest(BaseModel):
    payment_status: Literal["paid", "unpaid", "failed", "verifying"]
    payment_ref: str | None = Field(default=None, max_length=80)
    send_email: bool = True


class OrderTransferConfirmRequest(BaseModel):
    customer_phone: str | None = Field(default=None, max_length=32)
    transfer_ref: str | None = Field(default=None, max_length=60)


class SimulatorCompleteRequest(BaseModel):
    order_code: str = Field(..., min_length=4, max_length=32)
    txn_ref: str = Field(..., min_length=4, max_length=64)
    amount: int = Field(..., ge=0)
    sig: str = Field(..., min_length=16, max_length=128)
    outcome: Literal["success", "cancel", "insufficient"] = "success"


class PaymentSettingsUpdateRequest(BaseModel):
    bank_id: str = Field(..., min_length=2, max_length=12)
    account_no: str = Field(..., min_length=4, max_length=36)
    account_name: str = Field(..., min_length=2, max_length=80)
    template: Literal["compact2", "compact", "qr_only", "print"] = "compact2"

    @field_validator("bank_id")
    @classmethod
    def clean_bank_id(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if not re.match(r"^[A-Z0-9]{2,12}$", cleaned):
            raise ValueError("Mã ngân hàng NAPAS không hợp lệ (VD: VCB, MB, TCB, BIDV, ACB).")
        return cleaned

    @field_validator("account_no")
    @classmethod
    def clean_account_no(cls, v: str) -> str:
        cleaned = "".join(ch for ch in v.strip() if ch not in " .-")
        if not re.match(r"^[A-Za-z0-9]{4,30}$", cleaned):
            raise ValueError("Số tài khoản phải từ 4–30 ký tự số/chữ và không chứa ký tự đặc biệt.")
        return cleaned

    @field_validator("account_name")
    @classmethod
    def clean_account_name(cls, v: str) -> str:
        if "\r" in v or "\n" in v:
            raise ValueError("Tên chủ tài khoản không hợp lệ.")
        cleaned = " ".join(v.strip().split()).upper()
        if len(cleaned) < 2:
            raise ValueError("Vui lòng nhập tên chủ tài khoản.")
        return cleaned


class RefundBankInfoInput(BaseModel):
    bank_id: str = Field(..., min_length=2, max_length=12)
    account_no: str = Field(..., min_length=4, max_length=36)
    account_name: str = Field(..., min_length=2, max_length=80)

    @field_validator("bank_id")
    @classmethod
    def clean_bank_id(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if not re.match(r"^[A-Z0-9]{2,12}$", cleaned):
            raise ValueError("Mã ngân hàng NAPAS không hợp lệ (ví dụ: VCB, MB, TCB, BIDV, ACB).")
        return cleaned

    @field_validator("account_no")
    @classmethod
    def clean_account_no(cls, v: str) -> str:
        cleaned = "".join(ch for ch in v.strip() if ch not in " .-")
        if not re.match(r"^[A-Za-z0-9]{4,30}$", cleaned):
            raise ValueError("Số tài khoản nhận hoàn tiền phải từ 4 đến 30 ký tự hợp lệ.")
        return cleaned

    @field_validator("account_name")
    @classmethod
    def clean_account_name(cls, v: str) -> str:
        if "\r" in v or "\n" in v:
            raise ValueError("Tên chủ tài khoản không hợp lệ.")
        cleaned = " ".join(v.strip().split()).upper()
        if len(cleaned) < 2:
            raise ValueError("Vui lòng nhập tên chủ tài khoản nhận hoàn tiền.")
        return cleaned


class OrderCancelRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=400)
    customer_phone: str | None = Field(default=None, max_length=32)
    refund_bank_info: RefundBankInfoInput | None = None

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 3:
            raise ValueError("Vui lòng nêu lý do hủy đơn.")
        return s


class OrderRefundRequest(BaseModel):
    reason: str = Field(..., min_length=5, max_length=500)
    customer_phone: str | None = Field(default=None, max_length=32)
    refund_bank_info: RefundBankInfoInput

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: str) -> str:
        s = v.strip()
        if len(s) < 5:
            raise ValueError("Vui lòng mô tả cụ thể lý do yêu cầu hoàn tiền.")
        return s


class AdminRefundActionRequest(BaseModel):
    action: Literal["approve", "reject"]
    refund_ref: str | None = Field(default=None, max_length=80)
    refund_note: str | None = Field(default=None, max_length=400)
    send_email: bool = True
