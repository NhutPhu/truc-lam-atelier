# Hướng Dẫn Chạy Local AI (RAG), Thanh Toán Online, Email & Deploy 0₫ — TRÚC LÂM Atelier

Tài liệu này hướng dẫn từng bước chạy hệ thống **TRÚC LÂM Atelier** ở máy cá nhân (tận dụng GPU **RTX 4060** cho Local AI Ollama + Vector RAG), kích hoạt **Thanh toán trực tuyến VNPay Sandbox + VietQR động + Email xác nhận đơn thật 0₫**, trải nghiệm **Tài khoản khách hàng**, và deploy công khai **0₫ không cần thẻ tín dụng** lên **Render Free + Neon PostgreSQL Free** để nộp & thuyết trình môn Thương mại điện tử.

---

## 1. Chạy ngay trên máy cá nhân (Dev / Demo Local)

```bash
cd /home/finn/.gemini/antigravity/scratch/truc-lam-atelier
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Sau khi chạy thành công, mở các đường dẫn sau:
- **Cửa hàng:** `http://127.0.0.1:8000/`
- **Tài khoản khách hàng (Đăng nhập / Đăng ký / Đơn của tôi):** `http://127.0.0.1:8000/account.html`
  - Tài khoản khách hàng mẫu có sẵn: `khachhang@truclam.vn` / `truclam123` (đã gắn sẵn đơn `TL-2026-1003`).
  - Hoặc tự bấm tab **Đăng ký** để tạo tài khoản mới — khi đặt hàng ở `checkout.html`, Họ tên / SĐT / Email sẽ tự động điền sẵn và đơn hàng tự lưu vào mục **Đơn hàng của tôi**.
- **Tra cứu đơn hàng:** `http://127.0.0.1:8000/track.html` (mã mẫu: `TL-2026-1001`, `TL-2026-1002`, `TL-2026-1003`)
- **Trang Quản trị (Admin):** `http://127.0.0.1:8000/admin.html` (tài khoản mặc định: `admin` / `truclam2026`)
- **Tài liệu REST API (Swagger UI cho báo cáo):** `http://127.0.0.1:8000/docs`

---

## 2. Cấu Hình Thanh Toán Online Thật (0₫) — VNPay Sandbox 2.1.0 & VietQR Động

Hệ thống hỗ trợ 3 phương thức thanh toán chuẩn thương mại điện tử Việt Nam:
1. **VNPay Online (Thẻ ATM / QR / Visa — chuẩn chữ ký HMAC-SHA512 API 2.1.0)**
2. **Chuyển khoản nhanh VietQR động (chuẩn NAPAS 247 — `img.vietqr.io`)**
3. **Thanh toán khi nhận hàng (COD)**

### 2.1. Bật Cổng VNPay Sandbox Thật (0₫, không cần giấy phép kinh doanh)
> **Mặc định chạy ngay không cần cấu hình:** Nếu bạn để trống `VNP_TMN_CODE` và `VNP_HASH_SECRET`, hệ thống tự chuyển hướng sang **Cổng Mô Phỏng VNPay Sandbox** tích hợp sẵn (`/payment-sandbox.html`) có ký chữ ký số HMAC-SHA512 y hệt quy trình thật (test Thành công `00`, Không đủ số dư `51`, Hủy `24`, và nút **Thử thanh toán lại**).

Để nối thẳng sang cổng thật của VNPay (`sandbox.vnpayment.vn`):
1. Truy cập [sandbox.vnpayment.vn/devreg](https://sandbox.vnpayment.vn/devreg/) → điền email cá nhân để nhận ngay bộ khóa Sandbox miễn phí qua email:
   - `VNP_TMN_CODE` (Mã website / Terminal ID)
   - `VNP_HASH_SECRET` (Chuỗi bí mật tạo chữ ký `HMAC-SHA512`)
2. Dán 2 giá trị vào `.env` (hoặc mục Environment Variables trên Render) và đặt:
   - `PUBLIC_BASE_URL=https://<ten-app>.onrender.com` (khi chạy local để trống hoặc `http://127.0.0.1:8000`).
3. *(Tùy chọn trên Portal VNPay Merchant)*: dán IPN URL `https://<ten-app>.onrender.com/api/payments/vnpay/ipn` để VNPay gọi ngầm xác nhận thanh toán ngay cả khi khách đóng tab trình duyệt.
4. **Thẻ ATM test chuẩn của VNPay Sandbox (0₫, không trừ tiền thật):**
   - Ngân hàng: **NCB**
   - Số thẻ: `9704198526191432198`
   - Tên chủ thẻ: `NGUYEN VAN A`
   - Ngày phát hành: `07/15`
   - Mật khẩu OTP: `123456`

### 2.2. Tùy Chỉnh Chuyển Khoản VietQR Động (0₫)
Khi khách chọn **Chuyển khoản VietQR**, hệ thống tự tạo ảnh mã QR động (`img.vietqr.io`) chứa sẵn **đúng số tiền tổng đơn** và **nội dung chuyển khoản `TL-2026-XXXX`** (không cần khách nhập tay).

- **Cách nhanh nhất (không cần sửa code hay redeploy):** Vào `/admin.html` → đăng nhập → tab **Cài đặt Thanh toán & AI** → chọn ngân hàng, nhập số tài khoản & tên chủ tài khoản của bạn, **quét thử khung xem trước QR 10.000₫** ngay trên màn hình rồi bấm **Lưu tài khoản VietQR**.
- Hoặc đặt giá trị mặc định ban đầu qua `.env` / Render: `VIETQR_BANK_ID`, `VIETQR_ACCOUNT_NO`, `VIETQR_ACCOUNT_NAME`.

Sau khi kiểm tra nhận tiền, vào `/admin.html` → tab **Đơn hàng** → bấm nút **"Xác nhận thu tiền"** (hệ thống tự động gửi email biên nhận đã thanh toán cho khách).

---

## 3. Gửi Email Xác Nhận Đơn Hàng Thật Về Hộp Thư Khách (0₫)

Hệ thống gửi email HTML thiết kế theo tông màu thủ công sang trọng của **TRÚC LÂM Atelier** (kèm bảng sản phẩm, mã giảm giá, tổng thanh toán, mã QR VietQR nếu chưa chuyển khoản và nút mở trang tra cứu đơn) ngay sau khi khách đặt hàng COD/VietQR hoặc ngay khi VNPay báo thanh toán thành công `00`.

### Cách 1: Brevo Free HTTPS API *(Khuyên dùng cho Render Free — 300 mail/ngày, 0₫)*
Render Free đôi khi hạn chế cổng SMTP ra ngoài, còn Brevo chạy qua **HTTPS cổng 443** nên hoạt động 100% ổn định, gửi được tới **mọi địa chỉ email khách hàng** mà **không cần mua tên miền riêng**:
1. Đăng ký tài khoản miễn phí không cần thẻ tại [brevo.com](https://www.brevo.com) bằng chính Gmail của bạn.
2. Xác nhận email người gửi (Gmail bạn vừa dùng để đăng ký mặc định đã được xác thực).
3. Vào **Settings → SMTP & API → API Keys** → bấm **Generate a new API key**.
4. Điền vào `.env` hoặc Render Environment:
   - `BREVO_API_KEY=xkeysib-...`
   - `MAIL_FROM_EMAIL=<gmail-cua-ban>@gmail.com`
   - `MAIL_FROM_NAME=TRÚC LÂM Atelier`

### Cách 2: Gmail App Password qua SMTP SSL (Cổng 465 — 0₫, rất tiện chạy local)
1. Vào [myaccount.google.com/security](https://myaccount.google.com/security) → bật **Xác minh 2 bước (2-Step Verification)**.
2. Tìm mục **Mật khẩu ứng dụng (App passwords)** → tạo mật khẩu mới cho ứng dụng tên `Truc Lam Atelier` → copy chuỗi **16 ký tự**.
3. Điền vào `.env`:
   - `SMTP_HOST=smtp.gmail.com`
   - `SMTP_PORT=465`
   - `SMTP_USER=<gmail-cua-ban>@gmail.com`
   - `SMTP_PASSWORD=<16-ky-tu-app-password>`
   - `MAIL_FROM_EMAIL=<gmail-cua-ban>@gmail.com`

> **Lưu ý an toàn:** Nếu bạn chưa điền cả Brevo lẫn Gmail, việc đặt hàng vẫn thành công bình thường — cột Email trên `/admin.html` sẽ hiển thị **`Chưa cấu hình`** thay vì báo lỗi. Khi bạn bổ sung cấu hình email xong, chỉ cần bấm nút **"Gửi lại mail"** ngay trong `/admin.html`.

---

## 4. Bật Local AI (Ollama) + Vector Embedding `bge-m3` trên Laptop RTX 4060

Máy có GPU RTX 4060 (8GB VRAM) chạy cực nhanh bộ đôi `qwen2.5:7b` (trả lời tiếng Việt mượt) + `bge-m3` (Vector Embedding đa ngôn ngữ chuẩn tiếng Việt):

```bash
# 1. Cài Ollama (chỉ cần chạy 1 lần)
curl -fsSL https://ollama.com/install.sh | sh

# 2. Tải 2 model về máy (khoảng ~5.5 GB tổng cộng)
ollama pull qwen2.5:7b
ollama pull bge-m3

# 3. Kiểm tra Ollama đang nghe ở cổng 11434
curl http://127.0.0.1:11434/api/tags
```

Khi khởi động lại `uvicorn backend.main:app`, hệ thống sẽ tự nhận `OLLAMA_BASE_URL=http://127.0.0.1:11434`, tự tạo Vector Embedding `bge-m3` cho toàn bộ 12 tác phẩm + 6 tài liệu kiến thức decor (lưu cache tại `backend/rag/.embed_cache.json`) và chạy ở chế độ **`Vector + BM25 RAG · Local AI Ollama`**.

---

## 5. Deploy Công Khai 0₫ Lên Internet (Không Cần Thẻ Tín Dụng)

### Bước 1: Tạo Database PostgreSQL miễn phí trên Neon (0₫)
1. Đăng ký tài khoản miễn phí bằng GitHub tại [neon.tech](https://neon.tech).
2. Tạo Project mới → chọn Region gần Việt Nam nhất (**Singapore**).
3. Copy chuỗi kết nối **Connection String** (dạng `postgresql://user:pass@ep-xxx.aws.neon.tech/neondb?sslmode=require`).
   *(Backend tự động chuyển đổi `postgres://` / `postgresql://` sang driver `postgresql+psycopg://`, tự migrate các cột thanh toán/email/tài khoản, và tự nạp 12 sản phẩm + 2 voucher + 1 tài khoản khách mẫu + 3 đơn mẫu ngay lần khởi chạy đầu tiên).*

### Bước 2: Đưa code lên GitHub & Deploy 1-Click lên Render Free (0₫)
1. Push mã nguồn dự án lên 1 repository GitHub của bạn.
2. Đăng ký tài khoản miễn phí tại [render.com](https://render.com) → chọn **New → Blueprint** → chọn repository GitHub (Render sẽ tự đọc file `render.yaml`).
3. Điền các biến môi trường:
   - `DATABASE_URL`: dán chuỗi Neon PostgreSQL ở Bước 1.
   - `PUBLIC_BASE_URL`: URL Render của bạn (VD `https://truc-lam-atelier.onrender.com` — có thể cập nhật sau khi Render tạo tên miền xong).
   - `ADMIN_PASSWORD`: đặt mật khẩu quản trị riêng cho nhóm bạn (VD `truclam2026`).
   - `GROQ_API_KEY` *(tùy chọn 0₫)*: tạo miễn phí tại [console.groq.com](https://console.groq.com) để chatbot luôn có LLM 24/7 khi tắt laptop.
   - `VNP_TMN_CODE`, `VNP_HASH_SECRET` *(tùy chọn 0₫)*: từ email đăng ký VNPay Sandbox (để trống vẫn chạy được cổng mô phỏng VNPay tích hợp sẵn).
   - `BREVO_API_KEY`, `MAIL_FROM_EMAIL` *(rất nên điền để gửi email xác nhận đơn thật 0₫)*.
4. Bấm **Apply** và chờ ~2 phút → bạn sẽ nhận link HTTPS chính thức dạng `https://truc-lam-atelier.onrender.com` để ghi vào báo cáo Word/PDF!

---

## 6. Kịch Bản Nối Local AI RTX 4060 Vào Link Render Ngay Trước Giờ Thuyết Trình

Khi lên lớp bảo vệ đồ án, bạn có thể cho **chính website trên Render gọi về Local AI Ollama đang chạy trên laptop RTX 4060 của bạn** mà **không cần redeploy Render**:

1. Bật Ollama trên laptop (`ollama serve` hoặc dịch vụ Ollama đã tự chạy nền).
2. Cài nhanh `cloudflared` (0₫) và mở đường hầm tạm thời:
   ```bash
   cloudflared tunnel --url http://localhost:11434
   ```
   Lệnh này in ra một đường dẫn dạng `https://random-words-here.trycloudflare.com`.
3. Mở trang quản trị trên Render: `https://<ten-app>.onrender.com/admin.html` → đăng nhập → chọn tab **Cài đặt Local AI & Tunnel**.
4. Dán link `https://random-words-here.trycloudflare.com` vào ô **Ollama Base URL**, chọn chế độ **Tự động**, rồi bấm **"Lưu & Đồng bộ Vector RAG"**.
5. Quay lại cửa hàng, mở Chatbot góc phải dưới và thử hỏi *"Tư vấn đèn phòng khách 25m² tầm 4 triệu"* → badge dưới tin nhắn sẽ hiển thị **`Vector + BM25 RAG · Local AI Ollama`**!
6. Sau khi thuyết trình xong bạn cứ tắt laptop bình thường: khi giảng viên mở lại link Render ở nhà, **Circuit Breaker 3 giây** sẽ tự phát hiện tunnel đã đóng và chuyển mượt sang **Groq Free** hoặc **RAG nội bộ** — link nộp bài luôn hoạt động 24/7 không bao giờ lỗi 500!

### Mẹo giữ Render Free không bị ngủ (0₫)
Gói Render Free ngủ sau 15 phút không có truy cập (~30 giây thức dậy ở lần mở đầu). Để link luôn mở nhanh tức thì vào ngày báo cáo:
- Đăng ký miễn phí tại [uptimerobot.com](https://uptimerobot.com) → tạo HTTP Monitor ping `https://<ten-app>.onrender.com/api/health` mỗi **10–14 phút**.
