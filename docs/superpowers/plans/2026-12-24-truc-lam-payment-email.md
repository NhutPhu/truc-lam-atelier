# TRÚC LÂM Atelier — Online Payment (VNPay Sandbox + VietQR) & Real Order Email Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (or subagent-driven-development) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add real Vietnam online payment flows (VNPay Sandbox API 2.1.0 with `HMAC-SHA512` Return/IPN + dynamic NAPAS VietQR) and real HTML customer order confirmation emails (0₫ via Brevo HTTPS API or Gmail SMTP SSL) to TRÚC LÂM Atelier.

**Architecture:** Extends the existing FastAPI + SQLAlchemy 2.0 backend with 3 zero-dependency services (`vnpay.py`, `vietqr.py`, `mailer.py`) and 1 new router (`payments.py`), safely migrating 7 payment/email columns onto the existing `orders` table without data loss. Emails execute asynchronously in FastAPI `BackgroundTasks` so checkout/callbacks stay `< 200ms`, while a built-in signed VNPay Sandbox Simulator lets local demos exercise the exact HMAC-SHA512 redirect/callback path before real VNPay Sandbox keys are added.

**Tech Stack:** Python 3.12 stdlib (`hmac`, `hashlib`, `smtplib`, `email.mime`, `urllib.parse`, `zoneinfo`), FastAPI `BackgroundTasks`, `httpx`, SQLAlchemy 2.0, `img.vietqr.io`, Brevo Transactional API / Gmail SMTP SSL, Vanilla JS (`checkout.js`, `payment-result.js`, `track.js`, `admin.js`).

**Spec:** `/home/finn/.gemini/antigravity/scratch/truc-lam-atelier/docs/superpowers/specs/2026-12-24-truc-lam-payment-email-design.md`

## Global Constraints

- Zero cost (0₫, no credit card): VNPay Sandbox (`sandbox.vnpayment.vn`), NAPAS VietQR (`img.vietqr.io`), Brevo Free (300 emails/day HTTPS) or Gmail App Password SMTP SSL (port 465).
- Zero new heavy Python dependencies (keep Render Free RAM `< 150MB`).
- Safe schema upgrade: existing `truc_lam.db` / Neon Postgres `orders` table must receive the 7 new columns automatically via `ALTER TABLE` inspection on startup.
- Strict VNPay 2.1.0 security: GMT+7 timestamps (`Asia/Ho_Chi_Minh`), `vnp_Amount == order.total * 100`, `HMAC-SHA512` verified via `hmac.compare_digest` on UTF-8 bytes, unique per-attempt `vnp_TxnRef = f"{order_code}_{YYYYMMDDHHMMSS}"`, atomic idempotent SQL `WHERE order_code = :code AND payment_status != 'paid' AND status != 'cancelled'`.
- Never leak `VNP_HASH_SECRET`, `BREVO_API_KEY`, or `SMTP_PASSWORD` in logs or responses; email delivery failures must NEVER cause HTTP 500 on checkout or VNPay callbacks.
- Revenue in `/api/admin/stats` excludes `status == 'cancelled'` AND `payment_status in ('pending_online', 'failed')`.

## Review Focus

1. **VNPay callback spoofing & amount tampering** → forged `vnp_SecureHash` returns IPN `RspCode="97"` (and failed redirect); altered `vnp_Amount` returns IPN `RspCode="04"` without marking `paid`. (Pinned in Tasks 2 & 3)
2. **Idempotent Return + IPN double-firing** → calling Return and IPN back-to-back with `vnp_ResponseCode="00"` marks `paid` once, returns `RspCode="02"` on the second call, and dispatches the customer email **exactly once**. (Pinned in Task 3)
3. **Late VNPay `00` callback on Admin-cancelled order** → atomic guard `status != 'cancelled'` blocks reviving cancelled orders (IPN returns `RspCode="02"`, Return redirects with `reason=cancelled`). (Pinned in Task 3)
4. **VNPay retry `vnp_TxnRef` uniqueness & scope** → `POST /api/payments/vnpay/retry/{code}` generates a fresh `vnp_txn_ref` distinct from the prior attempt, and rejects non-VNPay, `paid`, or `cancelled` orders with HTTP 400. (Pinned in Task 3)
5. **Email delivery isolation & existing DB schema migration** → simulated SMTP/Brevo timeout records `email_status="failed"` without breaking `POST /api/orders` (still HTTP 201), and `ensure_order_columns` cleanly migrates a pre-existing `orders` table missing the 7 new columns. (Pinned in Tasks 1 & 2)

---

### Task 1: Settings, 7 New `Order` Columns & Safe Auto-Migration

**Files:**
- Modify: `backend/config.py`, `backend/models.py`, `backend/database.py`, `backend/seed.py`
- Test: `tests/test_payment_schema.py`

**Interfaces:**
- Produces:
  - Extended `Settings` fields (`PUBLIC_BASE_URL`, `VNP_TMN_CODE`, `VNP_HASH_SECRET`, `VNP_PAYMENT_URL`, `VIETQR_BANK_ID`, `VIETQR_ACCOUNT_NO`, `VIETQR_ACCOUNT_NAME`, `VIETQR_TEMPLATE`, `BREVO_API_KEY`, `MAIL_FROM_EMAIL`, `MAIL_FROM_NAME`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`).
  - `Order` columns: `payment_status`, `payment_ref`, `vnp_txn_ref`, `paid_at`, `email_status`, `email_error`, `email_sent_at`.
  - `backend.database.ensure_order_columns(target_engine)` (idempotent `ALTER TABLE` migration for pre-existing DBs).

- [ ] **Step 1: Write failing tests in `tests/test_payment_schema.py`**
  Test that creating an old-schema `orders` table (without the 7 columns) and calling `ensure_order_columns(engine)` cleanly adds all 7 columns without losing existing rows, and that `seed_database` populates `payment_status` (`paid` for `TL-2026-1001`/`1002`, `unpaid` for `TL-2026-1003`).

- [ ] **Step 2: Run `pytest tests/test_payment_schema.py -v` to verify RED**

- [ ] **Step 3: Implement config fields, `Order` columns, `ensure_order_columns`, and seed updates**

- [ ] **Step 4: Run `pytest -v` to verify GREEN and commit**

---

### Task 2: VNPay 2.1.0 Service (`vnpay.py`), Dynamic VietQR (`vietqr.py`) & Dual 0₫ Mailer (`mailer.py`)

**Files:**
- Create: `backend/services/vnpay.py`, `backend/services/vietqr.py`, `backend/services/mailer.py`
- Test: `tests/test_vnpay_mailer.py`

**Interfaces:**
- Consumes: `backend.config.get_settings`, `backend.models.Order`.
- Produces:
  - `backend.services.vnpay`:
    - `is_vnpay_live_configured() -> bool`
    - `make_txn_ref(order_code: str) -> str`
    - `extract_order_code(vnp_txn_ref: str) -> str`
    - `build_vnpay_payment_url(order_code, txn_ref, amount_vnd, client_ip, return_url, secret, tmn_code, payment_url) -> str`
    - `verify_vnpay_signature(params: dict[str, str], secret: str) -> bool`
    - `build_simulator_url(...)` & `sign_simulator_callback(...)`
    - `vnpay_response_message(code: str) -> str`
  - `backend.services.vietqr.build_vietqr_info(order_code: str, amount_vnd: int) -> dict`
  - `backend.services.mailer`:
    - `is_email_configured() -> bool`
    - `render_order_email_html(order_dict: dict, public_base_url: str, event_type: str = "order_created") -> tuple[str, str, str]` (`subject, text_body, html_body`)
    - `send_order_email(order_dict: dict, public_base_url: str, event_type: str = "order_created") -> dict` (`status: sent|skipped|failed`, `provider`, `error`)
    - `dispatch_order_email_task(order_code: str, public_base_url: str, event_type: str, session_factory=None) -> None`

- [ ] **Step 1: Write failing tests in `tests/test_vnpay_mailer.py`**
  Test:
  - `build_vnpay_payment_url` outputs sorted `vnp_*` params with `vnp_Amount == amount * 100`, valid `vnp_SecureHash`, and `verify_vnpay_signature` returns `True` for intact params and `False` if any param (e.g. `vnp_Amount`) is tampered.
  - `build_vietqr_info("TL-2026-1001", 3900000)` generates valid `img.vietqr.io` URL containing `amount=3900000` and `addInfo=TL-2026-1001`.
  - `render_order_email_html` escapes customer HTML (XSS-safe), includes order code, formatted VND total, tracking URL, and embeds VietQR only for unpaid `bank` orders.
  - `send_order_email` uses Brevo HTTP API when `BREVO_API_KEY` is set (mocked `httpx.post`), falls back to SMTP SSL when `SMTP_USER/SMTP_PASSWORD` set (mocked `smtplib.SMTP_SSL`), returns `skipped` when unconfigured, and catches network errors returning `failed` without throwing (Review Focus #5).

- [ ] **Step 2: Run `pytest tests/test_vnpay_mailer.py -v` to verify RED**

- [ ] **Step 3: Implement `vnpay.py`, `vietqr.py`, and `mailer.py`**

- [ ] **Step 4: Run `pytest -v` to verify GREEN and commit**

---

### Task 3: Payment Routes (`payments.py`), Order & Admin Integration (`orders.py`, `admin.py`, `main.py`)

**Files:**
- Create: `backend/routers/payments.py`
- Modify: `backend/schemas.py`, `backend/routers/orders.py`, `backend/routers/admin.py`, `backend/main.py`
- Test: `tests/test_payment_flows.py`

**Interfaces:**
- Consumes: `backend.services.{vnpay,vietqr,mailer}`, `backend.models.Order`, `backend.auth.require_admin`.
- Produces:
  - `GET /api/payments/config`
  - `GET /api/payments/vnpay/return`, `GET /api/payments/vnpay/ipn`
  - `POST /api/payments/vnpay/retry/{order_code}`, `POST /api/payments/simulator/complete`
  - `PATCH /api/admin/orders/{order_code}/payment`, `POST /api/admin/orders/{order_code}/resend-email`
  - Extended `POST /api/orders` (returns `payment_status`, `payment_url`, `vietqr`, `email_status`) & `GET /api/orders/track`.

- [ ] **Step 1: Write failing tests in `tests/test_payment_flows.py`**
  Test:
  - Creating a `bank` order returns `vietqr.qr_url` and dispatches background email task.
  - Creating a `vnpay` order returns `payment_status="pending_online"`, `payment_url`, does NOT send email yet, and is excluded from `/api/admin/stats` `total_revenue`.
  - Valid signed VNPay `return` (`vnp_ResponseCode=00`) marks `payment_status="paid"`, advances `status="crafting"`, dispatches confirmation email ONCE, redirects 302 to `/payment-result.html?code=...&status=paid`, and subsequent `ipn` call returns `RspCode="02"` without sending a duplicate email (Review Focus #2).
  - Tampered `vnp_SecureHash` returns IPN `RspCode="97"`; tampered `vnp_Amount` returns IPN `RspCode="04"` (Review Focus #1).
  - Late `00` IPN on a `cancelled` order returns `RspCode="02"` and keeps status `cancelled` (Review Focus #3).
  - Failed VNPay return (`vnp_ResponseCode=24`) sets `payment_status="failed"`; `POST /api/payments/vnpay/retry/{code}` produces a fresh distinct `vnp_txn_ref` & `payment_url`; retry on a `cod` or `paid` order returns HTTP 400 (Review Focus #4).
  - Admin `PATCH /api/admin/orders/{code}/payment` marks `paid` (rejecting 400 on `cancelled`) and `POST /api/admin/orders/{code}/resend-email` sends email and updates `email_status`.

- [ ] **Step 2: Run `pytest tests/test_payment_flows.py -v` to verify RED**

- [ ] **Step 3: Implement `payments.py` and update `schemas.py`, `orders.py`, `admin.py`, `main.py`**

- [ ] **Step 4: Run `pytest -v` to verify GREEN and commit**

---

### Task 4: Frontend Checkout VNPay/VietQR, Result & Simulator Pages, Track & Admin Updates

**Files:**
- Create: `payment-result.html`, `js/payment-result.js`, `payment-sandbox.html`
- Modify: `checkout.html`, `js/checkout.js`, `js/api.js`, `js/track.js`, `admin.html`, `js/admin.js`, `tests/validate_html.py`

**Interfaces:**
- Consumes: `GET /api/payments/config`, `POST /api/orders`, `POST /api/payments/vnpay/retry/{code}`, `POST /api/payments/simulator/complete`, `PATCH /api/admin/orders/{code}/payment`, `POST /api/admin/orders/{code}/resend-email`.

- [ ] **Step 1: Extend `tests/validate_html.py` to cover `payment-result.html` and `payment-sandbox.html` (exempting `js/payment-result.js` from zero-`fetch`) and verify RED**

- [ ] **Step 2: Update `js/api.js`, `checkout.html`, and `js/checkout.js`**
  - Replace mock Card option with **Thanh toán trực tuyến VNPay (ATM / QR / Thẻ)** (`value="vnpay"`), showing sandbox test card hint (`NCB 9704198526191432198`, OTP `123456`).
  - On `vnpay` submit: clear cart and `window.location.href = apiRes.payment_url`.
  - On `bank` submit: render live dynamic VietQR `<img>` (`apiRes.vietqr.qr_url`) + exact amount & content + email delivery note inside `#order-confirmation`.

- [ ] **Step 3: Create `payment-result.html`, `js/payment-result.js`, and `payment-sandbox.html`**
  - `payment-result.html`: fetches order status via `/api/orders/track`, shows paid receipt (transaction ref, email note, link to `track.html`) or failure screen with 1-click *"Thử thanh toán lại VNPay"* button.
  - `payment-sandbox.html`: clean VNPay Sandbox simulator UI when real keys aren't configured yet, calling `POST /api/payments/simulator/complete` to redirect through the real HMAC-verified `/api/payments/vnpay/return`.

- [ ] **Step 4: Update `js/track.js`, `admin.html`, and `js/admin.js`**
  - `track.js`: display `payment_status` badge, dynamic VietQR card if unpaid `bank`, and *"Thử thanh toán lại VNPay"* button if `vnpay` + `failed`/`pending_online`.
  - `admin.html` & `admin.js`: display payment & email badges in Orders table + 1-click **"Xác nhận đã thu"** and **"Gửi lại Email"** action buttons.

- [ ] **Step 5: Run `validate_html.py` across all 8 HTML pages + `pytest -v` to verify GREEN and commit**

---

### Task 5: Deployment Docs (`.env.example`, `render.yaml`, `DEPLOY.md`) & Live E2E Browser QA

**Files:**
- Modify: `.env.example`, `render.yaml`, `DEPLOY.md`

- [ ] **Step 1: Update `.env.example`, `render.yaml`, and `DEPLOY.md`**
  Add clear Vietnamese instructions for:
  1. Đăng ký VNPay Sandbox 0₫ (`sandbox.vnpayment.vn`), thẻ test NCB `9704198526191432198` (OTP `123456`), gắn `VNP_TMN_CODE`, `VNP_HASH_SECRET`, `PUBLIC_BASE_URL`.
  2. Cấu hình Brevo Free API Key (300 email/ngày 0₫, khuyên dùng trên Render Free) hoặc Gmail App Password SMTP SSL (0₫).
  3. Tùy chỉnh tài khoản ngân hàng VietQR (`VIETQR_BANK_ID`, `VIETQR_ACCOUNT_NO`, `VIETQR_ACCOUNT_NAME`).

- [ ] **Step 2: Run full automated suite (`pytest -v` + all 5 static validators)**

- [ ] **Step 3: Live Browser E2E QA on `uvicorn backend.main:app`**
  Verify:
  1. Checkout with **VNPay** → redirects to `payment-sandbox.html` → click Cancel (`24`) → `payment-result.html?status=failed` → click **"Thử thanh toán lại VNPay"** → click Pay Success (`00`) → `payment-result.html?status=paid` with transaction ref & status updated to `Đang chuẩn bị & đóng kiện`!
  2. Checkout with **VietQR động (`bank`)** → confirmation screen renders real `img.vietqr.io` QR image with exact order total & `TL-2026-XXXX`!
  3. Admin Dashboard (`admin.html`) → shows `Đã thanh toán` for VNPay order, `Chờ thanh toán` for VietQR order, click **"Xác nhận đã thu"** & **"Gửi lại Email"** → updates live with 0 console errors!

- [ ] **Step 4: Commit config/docs and run final branch verification**
