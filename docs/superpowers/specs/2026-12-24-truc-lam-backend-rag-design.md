# Thiết kế Backend, Chatbot Local AI (RAG) & Deploy 0₫ — TRÚC LÂM Atelier

**Ngày lập:** 24/12/2026  
**Thư mục dự án:** `/home/finn/.gemini/antigravity/scratch/truc-lam-atelier/`  
**Mục đích:** Nâng cấp website frontend **TRÚC LÂM Atelier** thành hệ thống thương mại điện tử Full-Stack có **Chatbot AI tư vấn decor & tra cứu sản phẩm bằng RAG**, deploy công khai **chi phí 0₫** phục vụ báo cáo và thuyết trình môn Thương mại điện tử (không bán hàng thu tiền thật).  
**Trạng thái:** Đã rà soát kỹ thuật — Chờ người dùng phê duyệt

---

## 1. Mục tiêu & Lý do (Intent & The Why)

Frontend 4 trang (`index.html`, `shop.html`, `product.html`, `checkout.html`) hiện đang chạy bằng dữ liệu tĩnh (`js/data.js`) và `localStorage`. Để đáp ứng yêu cầu **báo cáo môn Thương mại điện tử có deploy thực tế**, hệ thống cần:
1. **Backend TMĐT thật chuẩn REST API:** Quản lý sản phẩm/biến thể, kiểm tra voucher, **server tự tính lại toàn bộ tiền đơn hàng**, lưu đơn vào database bền vững, cho khách **tra cứu trạng thái đơn** và cho quản trị viên **quản lý đơn/sản phẩm** qua Admin Dashboard.
2. **Chatbot AI dùng Local AI + RAG chính xác:** Tư vấn phối decor tre nứa và tra cứu đúng sản phẩm phù hợp với nhu cầu (ngân sách, diện tích/loại phòng, phong cách, quà tặng) từ dữ liệu thật trong database — tuyệt đối không bịa sản phẩm hay sai giá.
3. **Vận hành & Deploy 0₫ không cần thẻ tín dụng:** Chạy Local AI cực mượt trên máy RTX 4060 (8GB VRAM) lúc thuyết trình, đồng thời vẫn giữ link HTTPS công khai trên **Render Free (512MB RAM)** hoạt động ổn định 24/7 khi giảng viên chấm bài.

---

## 2. Phạm vi: Mục tiêu, Ngoài phạm vi & Điều cần tránh

### Mục tiêu (Goals)
- **0₫ hoàn toàn:** Render Free (Web + API) + Neon/Supabase PostgreSQL Free (DB bền vững) + Ollama Local AI (`qwen2.5:7b` + `bge-m3` trên RTX 4060) + Cloudflare Quick Tunnel miễn phí khi demo thuyết trình + fallback Groq Free / RAG-only nội bộ khi chạy 24/7.
- **Tài liệu API tự động (`/docs`):** FastAPI Swagger UI giúp trình diễn trực quan kiến trúc RESTful API trong báo cáo môn học.
- **Pipeline RAG chuẩn mực, minh bạch:** Chunking có metadata → Hybrid Retrieval (Vector Cosine Similarity + BM25/TF-IDF tiếng Việt + lọc cấu trúc theo ngân sách/danh mục/không gian) → Grounded Prompt → trả về câu tư vấn kèm **thẻ sản phẩm thật** (ảnh, giá, link `product.html?id=...`, nút `+ Thêm vào giỏ`) và **nguồn trích dẫn RAG**.
- **Đầy đủ vòng đời đơn hàng TMĐT:** Khách đặt hàng (`checkout.html`) → nhận mã `TL-2026-XXXX` → tra cứu trạng thái (`track.html`) → Admin đăng nhập (`admin.html`) cập nhật trạng thái đơn → khách thấy cập nhật ngay lập tức.
- **Tương thích ngược `file://`:** Frontend tự phát hiện đang chạy qua HTTP server hay mở file tĩnh để giữ nguyên hoạt động không vỡ khi mở offline.

### Ngoài phạm vi (Non-Goals)
- Không tích hợp cổng thanh toán thu tiền thật (VNPay/MoMo/Stripe) — giữ luồng COD & VietQR minh họa.
- Không gửi email SMTP thương mại / SMS / Zalo OA doanh nghiệp.
- Không nạp thư viện ML nặng (`PyTorch`, `sentence-transformers`, `langchain`) vào container Render Free để tránh vượt giới hạn 512MB RAM.

### Điều tuyệt đối tránh (Anti-Goals)
- Chạy Local LLM trực tiếp trong container Render Free 512MB (chắc chắn crash OOM).
- Tin tưởng giá tiền hoặc tổng đơn gửi từ phía trình duyệt khi tạo đơn hàng.
- Chatbot bịa sản phẩm không có trong catalog, báo sai giá, hoặc trả lỗi 500 khi tắt Ollama / hết quota API.

---

## 3. Ràng buộc kỹ thuật (Constraints)

- **Backend stack:** Python 3.12 (có sẵn trên máy), `FastAPI`, `Uvicorn`, `SQLAlchemy 2.0`, `Pydantic v2`, `httpx`, `psycopg[binary]` (cho PostgreSQL), `python-dotenv`.
- **Database kép không cần đổi code:** Mặc định dùng `SQLite` (`sqlite:///./truc_lam.db`) khi chạy local dev; tự chuyển sang `PostgreSQL` khi có biến môi trường `DATABASE_URL` (Neon/Supabase Free trên Render). Tự động seed 5 danh mục, 12 sản phẩm, 2 voucher (`TRUCLAM10`, `FREESHIP`) và 3 đơn hàng mẫu khi DB còn trống.
- **Giới hạn bộ nhớ trên Render Free:** Tổng RAM tiến trình Python `< 150MB`. Thuật toán TF-IDF/BM25 và Cosine Similarity được viết bằng Python chuẩn (`math`) không phụ thuộc `torch`/`numpy` nặng.
- **Bảo mật cơ bản cho link công khai:**
  - Rate-limit trong bộ nhớ theo IP: `/api/chat` tối đa `15 req/phút`, `/api/orders` tối đa `10 req/phút`.
  - Giới hạn đầu vào chat: tin nhắn tối đa `500` ký tự, lịch sử tối đa `6` lượt gần nhất.
  - Admin Auth: mật khẩu quản trị qua biến môi trường `ADMIN_PASSWORD` (mặc định dev `truclam2026`), cấp token ký `HMAC-SHA256` có hạn 24 giờ, gửi qua header `Authorization: Bearer <token>`.
  - Không commit secrets (`.env` nằm trong `.gitignore`, cung cấp `.env.example`).

---

## 4. Phương án đã cân nhắc & Lựa chọn (Approaches)

| Phương án | Mô tả | Đánh đổi | Kết quả |
|---|---|---|---|
| **Phương án 1 — Cách 1 (Đã chọn):** FastAPI + Postgres Free + Hybrid RAG + Pluggable LLM (`Ollama Local/Tunnel` ↔ `Groq Free` ↔ `RAG-only`) trên Render Free | 1 URL HTTPS duy nhất trên Render Free 0₫; chạy Local AI `qwen2.5:7b` + `bge-m3` trên RTX 4060 khi dev/thuyết trình (qua Cloudflare Tunnel 0₫), tự fallback sang Groq Free / RAG-only khi tắt laptop. | Render Free ngủ sau 15 phút không ai vào (khắc phục bằng mở trước 1 phút hoặc UptimeRobot 0₫). Đổi lại link sống 24/7, 0₫, đầy đủ Local AI + Vector RAG chuẩn học thuật. | **Đã chọn** |
| **Phương án 1 — Cách 2:** Self-host 100% trên laptop RTX 4060 + Cloudflare Tunnel | Toàn bộ web + DB + Ollama chạy trên máy cá nhân, mở link tạm khi demo. | Tắt máy là link chết, giảng viên không chấm online sau giờ học được. | Không chọn |
| **Phương án 2:** Hugging Face Spaces Docker + SQLite | 0₫, 16GB RAM nhưng chỉ có CPU. | DB SQLite reset khi Space restart; suy luận CPU chậm (5–15s); tên miền `*.hf.space` kém giống web TMĐT. | Không chọn |

---

## 5. Thiết kế Cơ sở Dữ liệu (Database Schema — 6 Bảng)

1. **`categories`**:
   - `slug` (PK, VARCHAR), `name`, `short_name`, `tagline`, `image`, `sort_order` (INT).
2. **`products`**:
   - `id` (PK, VARCHAR), `sku` (UNIQUE), `name`, `category_slug` (FK → `categories.slug`), `base_price` (INT, VNĐ), `badge` (nullable), `is_featured` (BOOL), `is_active` (BOOL, mặc định `True`), `stock` (INT, mặc định `15`), `rating` (FLOAT), `review_count` (INT), `short_desc` (TEXT), `story` (TEXT), `artisan`, `village`, `craft_hours` (INT), `material` (TEXT), `dimensions`, `weight`, `care` (TEXT), `image`, `gallery_json` (JSON list), `finishes_json` (JSON list), `sizes_json` (JSON list `[{label, priceDelta, dimensions}]`), `spaces_json` (JSON list không gian gợi ý, VD `["phong-khach", "ban-an", "qua-tang"]`), `created_at` (DATETIME).
3. **`vouchers`**:
   - `code` (PK, VARCHAR uppercase), `type` (`'percent' | 'freeship'`), `value` (INT), `label`, `is_active` (BOOL), `used_count` (INT).
4. **`orders`**:
   - `order_code` (PK, VD `TL-2026-4821`), `customer_name`, `customer_phone`, `customer_email`, `city`, `address`, `note`, `shipping_method` (`'standard' | 'crate'`), `payment_method` (`'cod' | 'bank' | 'card'`), `voucher_code` (nullable), `subtotal` (INT), `discount` (INT), `standard_fee` (INT), `crate_fee` (INT), `total` (INT), `status` (`'pending' | 'crafting' | 'shipping' | 'completed' | 'cancelled'`), `items_json` (JSON snapshot từng món gồm `product_id`, `name`, `sku`, `image`, `size_label`, `finish_id`, `finish_name`, `unit_price`, `qty`), `created_at`, `updated_at`.
5. **`chat_logs`**:
   - `id` (PK auto), `session_id` (VARCHAR), `user_message` (TEXT), `assistant_reply` (TEXT), `recommended_product_ids_json` (JSON list), `retrieved_sources_json` (JSON list), `provider_used` (`'ollama' | 'groq' | 'rag_only'`), `retrieval_mode` (`'hybrid_vector' | 'lexical_structured'`), `latency_ms` (INT), `created_at`.
6. **`app_settings`** *(Đề xuất người thiết kế — hỗ trợ đổi link Cloudflare Tunnel không cần redeploy Render)*:
   - `key` (PK, VARCHAR), `value` (TEXT), `updated_at` (DATETIME). Lưu `ollama_base_url` và `llm_provider` (`auto` / `ollama` / `groq` / `rag_only`) để đổi ngay trong `admin.html` trước giờ thuyết trình.

---

## 6. Kiến trúc RAG & Local AI (`backend/rag/`)

### 6.1. Nguồn tri thức (Knowledge Base)
Gồm 2 nguồn hợp nhất tự động vào bộ chỉ mục RAG:
1. **Dynamic Product Chunks (từ bảng `products` đang `is_active=True`):** Mỗi sản phẩm tạo 1 tài liệu chuẩn hóa chứa tên, danh mục, giá gốc & giá các kích thước, kích thước chi tiết, chất liệu, làng nghề, nghệ nhân, số giờ đan, các tông tre hoàn thiện, không gian phù hợp (`spaces`), mô tả và hướng dẫn bảo quản. Tự động cập nhật bộ chỉ mục ngay khi Admin thêm/sửa/xóa sản phẩm!
2. **Static Decor & Policy Knowledge (`backend/knowledge/decor_guide.json`):** 6 bài kiến thức chuyên môn:
   - *Chọn kích thước đèn tre theo diện tích phòng & chiều cao trần* (phòng ăn, phòng khách, phòng ngủ, trần thấp < 2.8m vs trần cao).
   - *Phối tông màu tre (tự nhiên sáng / mật ong / nâu trầm / sơn mài) theo phong cách nội thất* (Japandi, Indochine, Wabi-Sabi, Tối giản hiện đại).
   - *Gợi ý quà tặng tân gia, khai trương theo từng tầm ngân sách* (dưới 1.5tr, 1.5–3tr, trên 3tr).
   - *Hướng dẫn bảo quản tre nứa bền đẹp, chống ẩm mốc & vệ sinh đèn tre*.
   - *Chính sách vận chuyển toàn quốc, freeship từ 2.000.000₫, đóng kiện gỗ bảo vệ (+120.000₫) & bảo hành mối mọt 24 tháng*.
   - *Câu chuyện làng nghề Phú Vinh, Bao La, Xuân Lai, Tăng Tiến & quy trình hun khói rơm 14 ngày*.

### 6.2. Query Parser & Hybrid Retrieval (`backend/rag/retriever.py`)
1. **Trích xuất ràng buộc từ câu hỏi tiếng Việt (Regex + chuẩn hóa không dấu NFD/`đ→d`):**
   - **Ngân sách:** Nhận diện tự nhiên *"dưới 2 triệu"*, *"dưới 1.5tr"*, *"tầm 3 triệu"*, *"từ 2 đến 4 triệu"*, *"500k–2tr"* → chuyển thành `(min_price, max_price)`.
   - **Loại sản phẩm & Không gian:** Nhận diện từ khóa đèn thả/đèn bàn/bình hoa/tượng/khay trà/đĩa tường/tranh/đôn/giỏ và phòng khách/bàn ăn/phòng ngủ/tân gia/quà tặng.
2. **Chấm điểm Hybrid:**
   - **Lexical BM25 tiếng Việt** (unigram + bigram không dấu) chạy siêu nhanh trong RAM `< 5MB`.
   - **Vector Cosine Similarity** (khi `OLLAMA_BASE_URL` hoạt động & model embedding `bge-m3` sẵn sàng): tính embedding của câu hỏi qua `POST /api/embeddings` (hoặc `/api/embed`) và so khớp cosine với cache vector của toàn bộ chunks. Điểm kết hợp: `0.55 * vector_score + 0.45 * lexical_score + structured_bonus`.
   - Khi chạy trên Render Free không có Ollama Embedding: tự động chuyển về `lexical_structured` (BM25 + lọc cứng ngân sách/không gian) — vẫn truy xuất chính xác mà tiêu tốn `< 10MB` RAM.
3. **Kết quả truy xuất:** Chọn **tối đa 3 sản phẩm phù hợp nhất** (ưu tiên thỏa điều kiện ngân sách nếu người dùng nêu giá) + **tối đa 2 đoạn kiến thức decor/chính sách** liên quan nhất.

### 6.3. Grounded Generation & Anti-Hallucination (`backend/rag/generator.py`)
- **System Prompt bắt buộc:**
  - Vai trò: Chuyên viên tư vấn decor của **TRÚC LÂM Atelier** (xưng "TRÚC LÂM", giọng ấm áp, tinh tế, súc tích 90–180 từ).
  - Ràng buộc trung thực: **Chỉ** được nhắc tới sản phẩm, giá, kích thước và chính sách có trong khối `[NGỮ CẢNH RAG]`; nếu khách hỏi món ngoài danh mục hoặc ngân sách quá thấp (VD: *"dưới 300k"*), phải nói rõ hiện xưởng chưa có mẫu trong tầm giá đó và gợi ý mẫu gần nhất hoặc gợi ý xem toàn bộ bộ sưu tập.
- **Chuỗi Provider tự động (Pluggable LLM Adapter + Fast-Fail Circuit Breaker):**
  1. **`ollama` (Ưu tiên khi bật `LLM_PROVIDER=ollama` hoặc `auto` có `OLLAMA_BASE_URL`):** Gọi `POST {OLLAMA_BASE_URL}/api/chat` với model mặc định `qwen2.5:7b` (`temperature: 0.35`, connect timeout `3s`, read timeout `25s`). **Circuit breaker:** nếu kết nối Ollama thất bại (VD khi bạn tắt laptop sau buổi thuyết trình), tự đánh dấu tạm ngưng gọi Ollama trong `60s` để chuyển ngay sang dự phòng trong `< 0.2s` thay vì bắt giảng viên đợi timeout 25s!
  2. **`groq` (Dự phòng cloud 0₫ khi `GROQ_API_KEY` được cấu hình):** Gọi endpoint OpenAI-compatible `https://api.groq.com/openai/v1/chat/completions` với model open-source `llama-3.3-70b-versatile` (timeout `15s`).
  3. **`rag_only` (Fallback cuối luôn sống 100%):** Tổng hợp câu trả lời tư vấn tiếng Việt tự nhiên ngay từ các đoạn kiến thức decor + danh sách sản phẩm vừa truy xuất kèm giải thích lý do phù hợp — đảm bảo không bao giờ lỗi 500 trong buổi thuyết trình.
- **Cấu trúc phản hồi `POST /api/chat`:**
  ```json
  {
    "reply": "Với phòng khách 25m² trần thấp và tầm ngân sách khoảng 4 triệu...",
    "products": [
      { "id": "den-van-may", "name": "Đèn Thả Trần Xoắn Ốc \"Vân Mây\"", "price": 4200000, "image": "assets/images/prod-den-van-may.jpg", "dimensions": "Ø 68 × C 42 cm", "village": "Làng nghề Phú Vinh, Hà Nội" }
    ],
    "sources": ["Sản phẩm: Đèn Thả Trần Xoắn Ốc \"Vân Mây\"", "Kiến thức: Chọn kích thước đèn theo diện tích phòng"],
    "provider_used": "ollama",
    "retrieval_mode": "hybrid_vector"
  }
  ```

---

## 7. Hợp đồng REST API (FastAPI)

### Public Storefront & Chatbot APIs
| Method | Endpoint | Chức năng |
|---|---|---|
| `GET` | `/api/health` | Kiểm tra tình trạng server, DB, số chunk RAG, trạng thái kết nối Ollama/Groq (dùng cho UptimeRobot ping). |
| `GET` | `/api/catalog` | Trả về toàn bộ `CATEGORIES`, `FINISHES`, `PRODUCTS` (đang active), `LOOKBOOK_HOTSPOTS`, `TESTIMONIALS` để frontend đồng bộ trong 1 lần gọi. |
| `GET` | `/api/products` | Lọc sản phẩm theo `category`, `finish`, `tag`, `min_price`, `max_price`, `search`, `sort`. |
| `GET` | `/api/products/{product_id}` | Chi tiết 1 sản phẩm (`404` nếu không tồn tại). |
| `POST` | `/api/vouchers/validate` | Input `{ code, subtotal, shipping_method }` → server kiểm tra voucher trong DB và trả về `{ valid, code, label, discount, standard_fee, crate_fee, total, message }`. |
| `POST` | `/api/orders` | Input thông tin khách hàng + danh sách `{ product_id, size_label, finish_id, qty }` + `shipping_method`, `payment_method`, `voucher_code`. **Server tự tra DB lấy giá biến thể, trừ tồn kho, áp voucher, tính tổng**, sinh mã `TL-2026-XXXX` (không trùng) và trả về đơn hàng đầy đủ. |
| `GET` | `/api/orders/track` | Query `?code=TL-2026-XXXX` → trả về trạng thái đơn hàng, các món đã đặt, tổng tiền và **che bớt SĐT/địa chỉ** (VD `0908***456`) để bảo vệ riêng tư khi tra cứu công khai. |
| `POST` | `/api/chat` | Input `{ message, history, session_id }` → chạy RAG + LLM Adapter → lưu `chat_logs` → trả về `{ reply, products, sources, provider_used, retrieval_mode }`. |

### Admin APIs (Header `Authorization: Bearer <token>`)
| Method | Endpoint | Chức năng |
|---|---|---|
| `POST` | `/api/admin/login` | Input `{ username, password }` (`username="admin"`, so với `ADMIN_PASSWORD`) → trả về HMAC token 24h. |
| `GET` | `/api/admin/stats` | Tổng số đơn hàng, doanh thu mô phỏng (không tính đơn đã hủy), số sản phẩm, tổng lượt tư vấn chatbot, phân bố provider RAG, top 5 sản phẩm được chatbot gợi ý nhiều nhất. |
| `GET` | `/api/admin/orders` | Danh sách toàn bộ đơn hàng (mới nhất trước), lọc theo `status`. |
| `PATCH` | `/api/admin/orders/{order_code}` | Cập nhật `status` (`pending` / `crafting` / `shipping` / `completed` / `cancelled`). Chuyển sang `cancelled` tự động hoàn trả `stock`; chuyển từ `cancelled` sang trạng thái khác tự trừ lại `stock` (giữ tự do chuyển trạng thái để dễ demo lại khi bảo vệ). |
| `GET` | `/api/admin/products` | Danh sách toàn bộ sản phẩm (kể cả đã ẩn) kèm tồn kho. |
| `POST` | `/api/admin/products` | Thêm sản phẩm mới (form tinh gọn: tên, SKU, danh mục, giá gốc, tồn kho, nhãn, mô tả ngắn, kích thước, không gian, chọn ảnh preset `assets/images/prod-*.jpg` hoặc URL `https://` — tự điền mặc định hợp lệ cho các trường biến thể/nghệ nhân để tránh lưu file trên ổ đĩa tạm của Render Free) → tự động re-index RAG. |
| `PATCH` | `/api/admin/products/{product_id}` | Sửa giá, tồn kho, `badge`, `is_active`, mô tả → tự động re-index RAG. |
| `DELETE` | `/api/admin/products/{product_id}` | Xóa mềm (`is_active=False`) để không làm hỏng lịch sử đơn hàng cũ → tự động re-index RAG. |
| `GET` | `/api/admin/chat-logs` | Xem 30 hội thoại chatbot gần nhất (kèm nguồn RAG & thời gian phản hồi ms). |
| `GET` / `PATCH` | `/api/admin/ai-settings` | Xem & cập nhật runtime `ollama_base_url` (chỉ cho phép `http://localhost:*`, `http://127.0.0.1:*` hoặc `https://*.trycloudflare.com` để chống SSRF) và `llm_provider`, đồng thời kích hoạt đồng bộ lại Vector RAG ngay mà không cần redeploy Render. |

### Static Frontend Serving
- FastAPI mount thư mục gốc dự án (`/assets`, `/css`, `/js`) và trả trực tiếp các trang `index.html`, `shop.html`, `product.html`, `checkout.html`, `track.html`, `admin.html` trên cùng 1 domain → **0 lỗi CORS, chỉ 1 link duy nhất để nộp báo cáo**.

---

## 8. Tích hợp Frontend & 2 Trang Mới

1. **API Bridge (`js/api.js`):**
   - Tự nhận diện môi trường HTTP (`http:` / `https:`) vs mở tĩnh (`file:`).
   - Khi chạy qua backend: nạp `GET /api/catalog` cập nhật `window.TrucLam.DATA` (có fallback êm ái về `data.js` nếu server mất kết nối), gọi `POST /api/vouchers/validate` & `POST /api/orders` ở `checkout.html`. Nếu sản phẩm có `stock <= 0`, hiển thị nhãn `"Tạm hết hàng"` và vô hiệu hóa nút thêm vào giỏ trên `shop.html`/`product.html`.
   - *(Đề xuất người thiết kế)* Cập nhật `tests/validate_html.py` để miễn trừ quy tắc cấm `fetch()` riêng cho 4 file kết nối API mới (`js/api.js`, `js/chatbot.js`, `js/track.js`, `js/admin.js`), vẫn giữ bảo vệ `file://` ở `data.js`/`store.js`/`ui.js`.
2. **Chatbot Widget nổi (`css/chatbot.css` + `js/chatbot.js`):**
   - Tích hợp tự động qua `UI.init()` trên mọi trang khách hàng (`index`, `shop`, `product`, `checkout`, `track`).
   - Thiết kế đồng bộ tông giấy dó `#F7F3EC`, tre hun `#8C5A32`, rêu trúc `#3B5242`.
   - Có **4 gợi ý nhanh** khi mới mở (*"Tư vấn đèn cho phòng khách 25m²"*, *"Quà tân gia dưới 2 triệu"*, *"Cách bảo quản đèn tre chống ẩm"*, *"Phối decor phong cách Japandi"*).
   - Hiển thị **thẻ sản phẩm tương tác** ngay dưới câu trả lời (ảnh 4:5 thu nhỏ, tên, giá thật, link `product.html?id=...` và nút `+ Giỏ hàng` gọi thẳng `Store.addToCart`).
   - Hiển thị thanh thông tin minh bạch nhỏ (*"RAG · 3 tác phẩm · Local AI qwen2.5:7b"* hoặc *"RAG · Fallback"*) giúp giảng viên đánh giá rõ cơ chế hoạt động.
3. **Trang Tra cứu đơn hàng (`track.html` + `js/track.js`):**
   - Gắn link *"Tra cứu đơn"* trên Header & nút tra cứu ngay trên thiệp xác nhận đơn ở `checkout.html` (tự điền `?code=TL-2026-XXXX`).
   - Hiển thị thanh tiến trình 4 bước trực quan (*Đã tiếp nhận → Đang chế tác/đóng kiện → Đang vận chuyển → Hoàn tất*) + chi tiết món đã đặt.
4. **Trang Quản trị (`admin.html` + `js/admin.js`):**
   - Màn hình đăng nhập gọn đẹp (có ghi chú tài khoản demo nếu ở chế độ dev), sau khi đăng nhập hiện 4 thẻ thống kê + 3 tab: **Đơn hàng** (đổi trạng thái 1 click), **Sản phẩm** (sửa giá/tồn kho/ẩn-hiện & thêm mới), **Nhật ký Chatbot RAG** (xem câu hỏi khách + nguồn truy xuất + độ trễ).

---

## 9. Cấu trúc Thư mục Mở rộng & Kế hoạch Deploy 0₫

```text
truc-lam-atelier/
├── index.html, shop.html, product.html, checkout.html  # Frontend hiện có (nối API + Chatbot)
├── track.html                                          # Mới: Tra cứu trạng thái đơn hàng
├── admin.html                                          # Mới: Admin Dashboard báo cáo TMĐT
├── css/
│   ├── tokens.css, base.css, layout.css, pages.css
│   └── chatbot.css                                     # Mới: Style widget Chatbot + Track + Admin
├── js/
│   ├── data.js, store.js, ui.js, home.js, shop.js, product.js, checkout.js
│   ├── api.js                                          # Mới: Bridge gọi FastAPI + fallback offline
│   ├── chatbot.js                                      # Mới: Widget Chatbot RAG tương tác
│   ├── track.js                                        # Mới: Tra cứu đơn hàng theo mã
│   └── admin.js                                        # Mới: Quản trị đơn hàng, sản phẩm & chat logs
├── backend/
│   ├── main.py                                         # FastAPI app, routers, static mount, rate limit
│   ├── config.py                                       # Env settings (DATABASE_URL, OLLAMA_BASE_URL, ...)
│   ├── database.py                                     # SQLAlchemy engine (SQLite local / Postgres cloud)
│   ├── models.py                                       # 5 ORM models
│   ├── schemas.py                                      # Pydantic request/response schemas
│   ├── auth.py                                         # HMAC-SHA256 Admin token auth
│   ├── seed.py                                         # Nạp 5 danh mục, 12 sản phẩm, 2 voucher, 3 đơn mẫu
│   ├── services/
│   │   └── pricing.py                                  # Logic tính giá biến thể, voucher, ship, kiện gỗ
│   ├── routers/
│   │   ├── catalog.py                                  # /api/catalog, /api/products
│   │   ├── orders.py                                   # /api/vouchers/validate, /api/orders, /api/orders/track
│   │   ├── chat.py                                     # /api/chat
│   │   └── admin.py                                    # /api/admin/*
│   ├── knowledge/
│   │   └── decor_guide.json                            # 6 tài liệu kiến thức decor & chính sách
│   └── rag/
│       ├── indexer.py                                  # Chunking DB + knowledge + optional Ollama embedding cache
│       ├── retriever.py                                # Query parser (ngân sách/không gian) + Hybrid BM25/Cosine
│       └── generator.py                                # Grounded prompt + Ollama / Groq / RAG-only chain
├── tests/
│   ├── test_pricing_orders.py                          # Pytest: giá server-side, voucher, tồn kho, tra cứu đơn
│   ├── test_rag_chat.py                                # Pytest: query parser, hybrid retrieval, anti-hallucination, fallback
│   ├── test_admin_api.py                               # Pytest: auth, đổi trạng thái đơn, CRUD sản phẩm re-index RAG
│   └── validate_*.py                                   # Bộ test frontend hiện có
├── requirements.txt
├── render.yaml                                         # Blueprint deploy 1-click lên Render Free
├── .env.example
└── DEPLOY.md                                           # Hướng dẫn từng bước deploy 0₫ + bật Ollama RTX 4060 & Cloudflare Tunnel
```

---

## 10. Phần để người xây dựng tự quyết định (Left to Builder)

- Cách thiết kế chi tiết thanh timeline trên `track.html` và layout bảng/modal trên `admin.html` miễn đồng bộ bảng màu `tokens.css`.
- Cấu trúc 3 đơn hàng mẫu trong `seed.py` để trang Admin và trang Tra cứu có dữ liệu đẹp ngay lần đầu mở.
- Trọng số cụ thể của BM25 (`k1`, `b`) và chi tiết câu văn mẫu trong bộ `rag_only` fallback.
- Quy tắc sinh mã đơn không trùng (kiểm tra DB trước khi lưu, thử lại tối đa 5 lần).
