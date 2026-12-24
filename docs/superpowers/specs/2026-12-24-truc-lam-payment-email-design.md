# Thiết kế Thanh Toán Online (VNPay Sandbox + VietQR Động) & Gửi Email Xác Nhận Đơn Hàng — TRÚC LÂM Atelier

**Ngày lập:** 24/12/2026  
**Thư mục dự án:** `/home/finn/.gemini/antigravity/scratch/truc-lam-atelier/`  
**Mục đích:** Bổ sung quy trình **thanh toán trực tuyến thật theo chuẩn Việt Nam (VNPay Sandbox API 2.1.0 + VietQR động chuẩn NAPAS)** và **gửi email HTML xác nhận đơn hàng thật tới hộp thư khách hàng** hoàn toàn **0₫**, phục vụ báo cáo & demo môn Thương mại điện tử trên Render Free.  
**Trạng thái:** Đã rà soát kỹ thuật — Chờ người dùng phê duyệt

---

## 1. Mục tiêu & Lý do (Intent & The Why)

Hệ thống hiện tại đã lưu đơn hàng thật vào PostgreSQL/SQLite và có Chatbot RAG + Admin Dashboard, nhưng bước thanh toán ở `checkout.html` mới dừng ở mức mô phỏng và chưa gửi email xác nhận thật cho khách hàng. Nâng cấp này hoàn thiện trọn vẹn vòng đời thương mại điện tử:
1. **Thanh toán trực tuyến VNPay chuẩn API 2.1.0:** Ký bảo mật `HMAC-SHA512`, chuyển hướng sang cổng `sandbox.vnpayment.vn`, nhận `Return URL` + `IPN` xác thực chữ ký và số tiền, tự động cập nhật trạng thái `paid` trên database.
2. **Chuyển khoản VietQR động chuẩn NAPAS:** Tự sinh mã QR ngân hàng thật chứa chính xác số tiền thanh toán và mã đơn `TL-2026-XXXX` (quét bằng ứng dụng ngân hàng Việt Nam tự điền đúng thông tin).
3. **Gửi Email HTML xác nhận đơn hàng thật (0₫):** Gửi trực tiếp vào hộp thư Gmail/Email khách hàng (kể cả email của giảng viên khi chấm bài) bằng **Brevo HTTPS API** (khuyên dùng trên Render Free) hoặc **Gmail SMTP SSL**, chạy nền không làm chậm checkout và theo dõi trạng thái gửi ngay trong Admin.

---

## 2. Phạm vi: Mục tiêu, Ngoài phạm vi & Điều cần tránh

### Mục tiêu (Goals)
- **Chi phí 0₫, không cần thẻ tín dụng hay giấy phép kinh doanh.**
- Tích hợp đúng chuẩn kỹ thuật **VNPay 2.1.0** (`HMAC-SHA512`, GMT+7 `Asia/Ho_Chi_Minh`, nhân `amount × 100`, xác thực Return URL & IPN chống giả mạo số tiền/chữ ký, xử lý idempotent không gửi trùng email).
- Hỗ trợ **chế độ VNPay Sandbox Simulator tích hợp sẵn** khi chạy local chưa điền `VNP_TMN_CODE`/`VNP_HASH_SECRET` (dùng đúng luồng ký `HMAC-SHA512` gọi về `/api/payments/vnpay/return`), và tự động chuyển sang cổng thật `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html` ngay khi cấu hình key VNPay Sandbox.
- Sinh ảnh **VietQR động (`img.vietqr.io`)** cho phương thức chuyển khoản ngân hàng.
- Gửi **Email HTML sang trọng** đồng bộ nhận diện TRÚC LÂM Atelier (`#F7F3EC`, `#1D1B18`, `#8C5A32`), kèm nút *"Tra cứu trạng thái đơn hàng"*, bảng sản phẩm, trạng thái thanh toán và ảnh VietQR (nếu chọn chuyển khoản).
- Quản trị viên trong `admin.html` xem được `payment_status`, `email_status`, có nút **"Xác nhận đã nhận tiền"** (cho đơn VietQR/COD) và **"Gửi lại email"**.

### Ngoài phạm vi (Non-Goals)
- Không ký hợp đồng merchant VNPay Live thu tiền thật.
- Không tích hợp hoàn tiền tự động (VNPay Refund API) hay webhook biến động số dư ngân hàng tự động.

### Điều tuyệt đối tránh (Anti-Goals)
- Cập nhật trạng thái `paid` chỉ dựa vào query string phía frontend mà không xác thực chữ ký `vnp_SecureHash` và đối chiếu `vnp_Amount == order.total * 100` ở backend.
- Làm treo hoặc báo lỗi 500 trang đặt hàng nếu dịch vụ email (Brevo/Gmail) bị chậm, sai mật khẩu, hoặc chưa cấu hình biến môi trường.
- Gửi trùng email xác nhận khi VNPay gọi cả `Return URL` lẫn `IPN` (hoặc người dùng F5 trang kết quả).

---

## 3. Ràng buộc kỹ thuật & Bảo mật (Constraints)

- **Stack:** Tiếp tục dùng Python 3.12 + FastAPI + SQLAlchemy 2.0 + `httpx` (gọi Brevo HTTP API) + thư viện chuẩn Python (`hmac`, `hashlib`, `smtplib`, `email.mime`, `urllib.parse`, `zoneinfo`). **Không thêm thư viện nặng mới** (giữ RAM Render Free `< 150MB`).
- **Tương thích dữ liệu cũ:** Tự động bổ sung các cột mới vào bảng `orders` nếu database đã tồn tại từ bản trước (không làm mất đơn hàng cũ).
- **Biến môi trường mới (cập nhật `.env.example`, `render.yaml`, `DEPLOY.md`):**
  - `PUBLIC_BASE_URL`: URL gốc công khai của web (VD `https://truc-lam-atelier.onrender.com`, mặc định lấy từ `request.base_url` khi chạy local).
  - `VNP_TMN_CODE`, `VNP_HASH_SECRET`, `VNP_PAYMENT_URL` (mặc định `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html`).
  - `VIETQR_BANK_ID` (mặc định `VCB`), `VIETQR_ACCOUNT_NO` (mặc định `00110068241988`), `VIETQR_ACCOUNT_NAME` (mặc định `TRUC LAM ATELIER`), `VIETQR_TEMPLATE` (mặc định `compact2`).
  - `BREVO_API_KEY`, `MAIL_FROM_EMAIL`, `MAIL_FROM_NAME` (mặc định `TRÚC LÂM Atelier`).
  - `SMTP_HOST` (mặc định `smtp.gmail.com`), `SMTP_PORT` (`465`), `SMTP_USER`, `SMTP_PASSWORD` (Google App Password 16 ký tự).
- **Bảo mật:** Không bao giờ log `VNP_HASH_SECRET`, `BREVO_API_KEY`, `SMTP_PASSWORD`; xác thực `vnp_SecureHash` bằng `hmac.compare_digest` với UTF-8 bytes; xóa giỏ hàng ngay khi `POST /api/orders` tạo đơn thành công (kể cả VNPay — nếu khách hủy giữa chừng sẽ thanh toán lại ngay trên đúng mã đơn đó qua nút *"Thử thanh toán lại VNPay"* trên `payment-result.html`/`track.html`, tránh bấm Back tạo đơn trùng & trừ tồn kho hai lần).
- **Thống kê doanh thu (`/api/admin/stats`):** Doanh thu mô phỏng chỉ tính các đơn không bị hủy (`status != 'cancelled'`) và không nằm ở trạng thái online chưa thu tiền (`payment_status not in ('pending_online', 'failed')`).

---

## 4. Phương án đã cân nhắc (Approaches)

| Hướng | Mô tả | Đánh đổi | Kết quả |
|---|---|---|---|
| **Hướng 1 (Đã chọn):** VNPay Sandbox 2.1.0 + VietQR động chuẩn NAPAS + Email kép (Brevo API / Gmail SMTP) | Cổng thanh toán chuẩn VN (HMAC-SHA512, Return + IPN, thẻ NCB test) kết hợp mã VietQR thật + email HTML thật 0₫. | Cần đăng ký key VNPay Sandbox (~2 phút, 0₫) để chuyển sang `sandbox.vnpayment.vn` (có sẵn Simulator nội bộ khi chưa gắn key). An toàn tuyệt đối khi demo nhiều lần. | **Đã chọn** |
| **Hướng 2:** PayOS / SePay Webhook chuyển tiền thật | Chuyển 2.000₫–5.000₫ tiền thật bằng tài khoản cá nhân để tự báo `paid`. | Cần liên kết tài khoản ngân hàng cá nhân của sinh viên. | Không chọn |
| **Hướng 3:** Gộp cả VNPay + PayOS + COD | Hỗ trợ cùng lúc nhiều cổng webhook. | Phức tạp hóa cấu hình deploy không cần thiết cho bài báo cáo. | Không chọn |

---

## 5. Mở rộng Cơ sở Dữ liệu (`orders` table)

Bổ sung **7 cột** vào bảng `orders` (có hàm nâng cấp an toàn `ensure_schema_columns(engine)` kiểm tra `inspect(engine).get_columns("orders")` và chạy `ALTER TABLE` khi thiếu cột):
- `payment_status`: `VARCHAR(24)`, mặc định `'unpaid'` (`'unpaid' | 'pending_online' | 'paid' | 'failed'`)
- `payment_ref`: `VARCHAR(80)`, nullable (lưu `vnp_TransactionNo` hoặc ghi chú xác nhận chuyển khoản)
- `vnp_txn_ref`: `VARCHAR(64)`, nullable (mã tham chiếu riêng cho từng lần thử VNPay dạng `{order_code}_{YYYYMMDDHHMMSS}` để tuân thủ quy tắc không trùng `vnp_TxnRef` trong ngày khi khách bấm thanh toán lại)
- `paid_at`: `DateTime(timezone=True)`, nullable
- `email_status`: `VARCHAR(24)`, mặc định `'pending'` (`'pending' | 'sent' | 'skipped' | 'failed'`)
- `email_error`: `Text`, nullable (lưu lý do nếu chưa cấu hình hoặc lỗi gửi)
- `email_sent_at`: `DateTime(timezone=True)`, nullable

*(Mở rộng `payment_method` trong schema: `'cod' | 'bank' | 'vnpay'`; giữ tương thích ngược nếu đơn cũ có `'card'`.)*

---

## 6. Luồng Nghiệp vụ Chi tiết

### 6.1. Luồng Thanh toán VNPay Sandbox 2.1.0 (`backend/services/vnpay.py` + `backend/routers/payments.py`)
1. Khách chọn **Thanh toán trực tuyến VNPay** trên `checkout.html` → gọi `POST /api/orders` (`payment_method="vnpay"`).
2. Server kiểm tra tồn kho, tính tiền, tạo đơn với `status="pending"`, `payment_status="pending_online"`, `email_status="pending"`, sinh `vnp_txn_ref = f"{order_code}_{YYYYMMDDHHMMSS}"` (duy nhất cho từng lần thử theo đúng chuẩn VNPay 2.1.0), và sinh **`payment_url`**:
   - Nếu có `VNP_TMN_CODE` & `VNP_HASH_SECRET`: ký `HMAC-SHA512` chuẩn VNPay 2.1.0 (múi giờ `Asia/Ho_Chi_Minh`, `vnp_Amount = total * 100`, `vnp_TxnRef = vnp_txn_ref`, `vnp_ReturnUrl = {base}/api/payments/vnpay/return`, hết hạn sau 15 phút) → trả về URL `https://sandbox.vnpayment.vn/paymentv2/vpcpay.html?...`.
   - Nếu chưa gắn key VNPay Sandbox: sinh URL tới trang simulator nội bộ `{base}/payment-sandbox.html?code={order_code}&txn_ref={vnp_txn_ref}&amount={total}&sig={hmac}` để demo ngay được toàn bộ luồng redirect + ký callback thật.
3. Trình duyệt xóa giỏ hàng và chuyển hướng khách sang `payment_url`.
4. **VNPay Return URL (`GET /api/payments/vnpay/return`):**
   - Xác thực `vnp_SecureHash` + trích `order_code = vnp_TxnRef.split("_")[0]` + kiểm tra tồn tại đơn + đối chiếu `int(vnp_Amount) == order.total * 100`.
   - Nếu đơn đã bị hủy (`status == 'cancelled'`): không hồi sinh đơn, redirect về `/payment-result.html?code={order_code}&status=failed&reason=cancelled`.
   - Nếu `vnp_ResponseCode == "00"` và `vnp_TransactionStatus == "00"`:
     - Cập nhật atomic `WHERE order_code = :code AND payment_status != 'paid' AND status != 'cancelled'` → `payment_status='paid'`, `payment_ref=vnp_TransactionNo`, `paid_at=utcnow()`, `status='crafting'` (nếu đang `pending`).
     - Chỉ khi `rowcount == 1` (lần xác nhận đầu tiên) mới kích hoạt `BackgroundTasks` gửi Email xác nhận đơn hàng!
     - Redirect 302 về `/payment-result.html?code={order_code}&status=paid`.
   - Nếu thất bại / khách bấm hủy: cập nhật `payment_status='failed'` (nếu chưa `paid` và chưa `cancelled`) → redirect 302 về `/payment-result.html?code={order_code}&status=failed&code_vnp={vnp_ResponseCode}`.
5. **VNPay IPN URL (`GET /api/payments/vnpay/ipn`):**
   - Cùng logic xác thực & idempotent như Return URL, trả về đúng JSON chuẩn VNPay:
     - `{"RspCode": "00", "Message": "Confirm Success"}`
     - `{"RspCode": "97", "Message": "Invalid Checksum"}`
     - `{"RspCode": "01", "Message": "Order not found"}`
     - `{"RspCode": "04", "Message": "Invalid amount"}`
     - `{"RspCode": "02", "Message": "Order already confirmed"}` (hoặc đã hủy)
6. **Thanh toán lại (`POST /api/payments/vnpay/retry/{order_code}`):** Chỉ áp dụng cho đơn có `payment_method == 'vnpay'`, `payment_status in ('failed', 'pending_online')` và `status != 'cancelled'`; sinh `vnp_txn_ref` mới kèm `payment_url` mới để khách bấm *"Thử thanh toán lại VNPay"* trên `payment-result.html` hoặc `track.html` không bị lỗi trùng mã giao dịch VNPay.

### 6.2. Luồng VietQR Động (`backend/services/vietqr.py`)
- Hàm `build_vietqr_info(order_code, total)` trả về:
  - `qr_url`: `https://img.vietqr.io/image/{BANK_ID}-{ACCOUNT_NO}-{TEMPLATE}.png?amount={total}&addInfo={quote(order_code)}&accountName={quote(account_name)}`
  - `bank_id`, `account_no`, `account_name`, `transfer_content` (`order_code`), `amount` (`total`).
- Gắn trực tiếp vào response của `POST /api/orders`, `GET /api/orders/track` (khi `payment_method == "bank"`), và nhúng vào Email xác nhận đơn hàng!

### 6.3. Luồng Gửi Email Xác Nhận Đơn Hàng (`backend/services/mailer.py`)
- **Thứ tự chọn kênh gửi 0₫:**
  1. Nếu có `BREVO_API_KEY` và `MAIL_FROM_EMAIL`: gọi `POST https://api.brevo.com/v3/smtp/email` qua `httpx` (timeout 10s, cổng 443 HTTPS — không bị chặn trên Render Free, gửi tới **mọi email khách hàng**).
  2. Ngược lại nếu có `SMTP_USER` và `SMTP_PASSWORD`: kết nối `smtplib.SMTP_SSL(SMTP_HOST, 465)` gửi email MIME multipart (`text/plain` + `text/html`).
  3. Ngược lại: không gửi, ghi `email_status='skipped'`, `email_error='Chưa cấu hình BREVO_API_KEY hoặc SMTP_USER/SMTP_PASSWORD'` (tuyệt đối không làm lỗi đặt hàng).
- **Nội dung Email HTML (`render_order_email_html`):**
  - Thiết kế tinh tế kiểu gallery TRÚC LÂM Atelier (bảng inline CSS tương thích Gmail/Outlook/Mobile).
  - Gồm: Tiêu đề *"Xác nhận đơn hàng TL-2026-XXXX — TRÚC LÂM Atelier"*, lời chào theo tên khách, mã đơn, badge trạng thái thanh toán, bảng tác phẩm (tên, kích thước, màu tre, số lượng, thành tiền), tóm tắt giảm giá/phí ship/đóng kiện gỗ/tổng thanh toán, địa chỉ giao hàng, ảnh mã VietQR (nếu chọn chuyển khoản chưa thanh toán), và nút CTA **"Tra cứu trạng thái đơn hàng"** dẫn tới `{PUBLIC_BASE_URL}/track.html?code={order_code}`.
- **Thực thi nền:** Chạy qua `FastAPI BackgroundTasks` (dùng DB session riêng để cập nhật `email_status = 'sent' | 'failed' | 'skipped'`, `email_sent_at`, `email_error`), đảm bảo `POST /api/orders` và callback VNPay phản hồi tức thì `< 200ms`.

---

## 7. Hợp đồng API Mới & Mở rộng

| Method | Endpoint | Chức năng |
|---|---|---|
| `GET` | `/api/payments/config` | Trả về cấu hình công khai cho checkout: `vnpay_configured` (`bool`), `vnpay_mode` (`"sandbox" | "simulator"`), `vietqr_bank_id`, `vietqr_account_no`, `vietqr_account_name`, `email_configured` (`bool`). |
| `GET` | `/api/payments/vnpay/return` | Callback trình duyệt từ VNPay (hoặc Simulator) → xác thực `HMAC-SHA512`, cập nhật `paid`/`failed`, gửi email nền, redirect 302 sang `/payment-result.html`. |
| `GET` | `/api/payments/vnpay/ipn` | Server-to-server IPN chuẩn VNPay → trả JSON `RspCode`/`Message`. |
| `POST` | `/api/payments/vnpay/retry/{order_code}` | Tạo lại `payment_url` mới cho đơn VNPay đang `failed`/`pending_online`. |
| `POST` | `/api/payments/simulator/complete` | Endpoint nội bộ chỉ hoạt động khi `vnpay_mode == "simulator"` (chưa gắn key VNPay thật): ký một callback `HMAC-SHA512` chuẩn và trả URL gọi thẳng vào `/api/payments/vnpay/return` để test luồng đầy đủ offline/local. |
| `PATCH` | `/api/admin/orders/{order_code}/payment` | *(Admin)* Đổi `payment_status` (`paid` / `unpaid` / `failed`, từ chối `400` nếu đơn đã `cancelled`, giữ độc lập với `order.status`). Khi `send_email=true` (mặc định của nút 1-click *"Xác nhận đã thu tiền"*), dùng lại template `render_order_email_html` ở chế độ `payment_confirmed` (hiện badge *Đã thanh toán*, bỏ khối QR) và cập nhật `email_status`/`email_sent_at`. |
| `POST` | `/api/admin/orders/{order_code}/resend-email` | *(Admin)* Gửi lại email xác nhận đơn hàng ngay lập tức và trả về `email_status` + `email_error`. |

---

## 8. Cập nhật Giao diện Frontend

1. **`checkout.html` & `js/checkout.js`:**
   - 3 phương thức thanh toán rõ ràng:
     - **COD** — Thanh toán khi nhận hàng.
     - **Chuyển khoản VietQR động chuẩn NAPAS** — hiển thị thông tin ngân hàng; đặt xong hiện ngay ảnh QR động `img.vietqr.io` đúng số tiền & mã đơn.
     - **Thanh toán trực tuyến VNPay (ATM / QR / Thẻ)** — ghi rõ thẻ test NCB `9704198526191432198` (OTP `123456`) khi ở chế độ Sandbox; đặt xong xóa giỏ hàng và chuyển thẳng sang `payment_url` (nếu hủy thanh toán có nút thử lại ngay trên đúng mã đơn đó!).
2. **`payment-result.html` & `js/payment-result.js` (Mới):**
   - Nhận kết quả từ `/api/payments/vnpay/return`, gọi `GET /api/orders/track?code=...` hiển thị đầy đủ trạng thái thanh toán, mã giao dịch `payment_ref`, thông báo email xác nhận đã gửi tới hộp thư khách, xóa giỏ hàng nếu `paid`, hoặc hiện nút *"Thử thanh toán lại VNPay"* nếu `failed`.
3. **`payment-sandbox.html` (Mới — chỉ dùng khi chưa cấu hình key VNPay Sandbox):**
   - Màn hình giả lập cổng VNPay gọn gàng (hiển thị mã đơn, số tiền, nút *"Xác nhận thanh toán thành công"* / *"Hủy giao dịch"*) để giảng viên & sinh viên vẫn chạy mượt 100% luồng trước khi dán key thật.
4. **`track.html` & `admin.html`:**
   - `track.html`: hiển thị badge `payment_status` (*Đã thanh toán* / *Chờ thanh toán* / *Thanh toán thất bại*) + hiển thị mã VietQR động nếu là đơn chuyển khoản chưa thanh toán.
   - `admin.html`: bảng Đơn hàng hiển thị thêm cột **Thanh toán & Email** kèm nút 1-click **"Xác nhận đã thu tiền"** và **"Gửi lại Email"**.

---

## 9. Phần để người xây dựng tự quyết định (Left to Builder)

- Bố cục chi tiết thẻ kết quả trên `payment-result.html` và `payment-sandbox.html` sao cho đồng bộ `tokens.css`.
- Nội dung bản text thuần (`text/plain`) đi kèm bản HTML trong email multipart.
- Danh sách mã lỗi phản hồi VNPay phổ biến hiển thị thân thiện bằng tiếng Việt (`24` Khách hủy giao dịch, `51` Tài khoản không đủ số dư, `65` Vượt hạn mức giao dịch...).
