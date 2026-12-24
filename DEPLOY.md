# Hướng Dẫn Chạy Local AI (RAG) & Deploy 0₫ — TRÚC LÂM Atelier

Tài liệu này hướng dẫn từng bước chạy hệ thống **TRÚC LÂM Atelier** ở máy cá nhân (tận dụng GPU **RTX 4060** cho Local AI Ollama + Vector RAG) và deploy công khai **0₫ không cần thẻ tín dụng** lên **Render Free + Neon PostgreSQL Free** để nộp & thuyết trình môn Thương mại điện tử.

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
- **Tra cứu đơn hàng:** `http://127.0.0.1:8000/track.html` (mã mẫu: `TL-2026-1001`, `TL-2026-1002`, `TL-2026-1003`)
- **Trang Quản trị (Admin):** `http://127.0.0.1:8000/admin.html` (tài khoản mặc định: `admin` / `truclam2026`)
- **Tài liệu REST API (Swagger UI cho báo cáo):** `http://127.0.0.1:8000/docs`

---

## 2. Bật Local AI (Ollama) + Vector Embedding `bge-m3` trên Laptop RTX 4060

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

## 3. Deploy Công Khai 0₫ Lên Internet (Không Cần Thẻ Tín Dụng)

### Bước 1: Tạo Database PostgreSQL miễn phí trên Neon (0₫)
1. Đăng ký tài khoản miễn phí bằng GitHub tại [neon.tech](https://neon.tech).
2. Tạo Project mới → chọn Region gần Việt Nam nhất (**Singapore**).
3. Copy chuỗi kết nối **Connection String** (dạng `postgresql://user:pass@ep-xxx.aws.neon.tech/neondb?sslmode=require`).
   *(Backend tự động chuyển đổi `postgres://` / `postgresql://` sang driver `postgresql+psycopg://` và tự nạp 12 sản phẩm + 2 voucher + 3 đơn mẫu ngay lần khởi chạy đầu tiên).*

### Bước 2: Đưa code lên GitHub & Deploy 1-Click lên Render Free (0₫)
1. Push mã nguồn dự án lên 1 repository GitHub của bạn.
2. Đăng ký tài khoản miễn phí tại [render.com](https://render.com) → chọn **New → Blueprint** → chọn repository GitHub (Render sẽ tự đọc file `render.yaml`).
3. Điền các biến môi trường:
   - `DATABASE_URL`: dán chuỗi Neon PostgreSQL ở Bước 1.
   - `ADMIN_PASSWORD`: đặt mật khẩu quản trị riêng cho nhóm bạn (VD `truclam2026`).
   - `GROQ_API_KEY` *(tùy chọn 0₫, rất nên gắn để link 24/7 vẫn có LLM open-source khi tắt laptop)*: đăng ký miễn phí không cần thẻ tại [console.groq.com](https://console.groq.com) → tạo API Key rồi dán vào đây.
4. Bấm **Apply** và chờ ~2 phút → bạn sẽ nhận link HTTPS chính thức dạng `https://truc-lam-atelier.onrender.com` để ghi vào báo cáo Word/PDF!

---

## 4. Kịch Bản Nối Local AI RTX 4060 Vào Link Render Ngay Trước Giờ Thuyết Trình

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
