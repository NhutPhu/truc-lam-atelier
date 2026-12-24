# TRÚC LÂM Atelier — Backend, Local AI RAG Chatbot & 0₫ Deploy Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the static TRÚC LÂM Atelier frontend into a full-stack FastAPI e-commerce platform with a hybrid Local-AI RAG decor & product-search chatbot, order tracking, admin dashboard, and zero-cost Render Free + Neon Postgres deployment blueprint.

**Architecture:** One unified Python 3.12 FastAPI application serves both `/api/*` REST endpoints (with Swagger `/docs`) and the existing static HTML/CSS/JS frontend on a single origin (zero CORS friction). SQLAlchemy 2.0 transparently targets SQLite locally and Neon/Supabase PostgreSQL via `DATABASE_URL` in production, while a custom lightweight Hybrid RAG engine (`BM25 + optional Ollama bge-m3 cosine similarity + structured budget/space filters`) drives a pluggable LLM chain (`Ollama local/Cloudflare Tunnel` → `Groq Free` → `RAG-only fallback`) kept strictly under 150MB RAM for Render Free.

**Tech Stack:** Python 3.12, FastAPI, Uvicorn, SQLAlchemy 2.0, Pydantic v2, `httpx`, `psycopg[binary]`, `pytest`, Vanilla JS (`api.js`, `chatbot.js`, `track.js`, `admin.js`), Ollama (`qwen2.5:7b` + `bge-m3`), Render Free + Neon PostgreSQL Free.

**Spec:** `/home/finn/.gemini/antigravity/scratch/truc-lam-atelier/docs/superpowers/specs/2026-12-24-truc-lam-backend-rag-design.md`

## Global Constraints

- Project directory: `/home/finn/.gemini/antigravity/scratch/truc-lam-atelier/`.
- Zero-cost deployment (0₫, no credit card): Render Free (`512MB RAM`, CPU-only) + Neon/Supabase PostgreSQL Free + Ollama Local on RTX 4060 / Cloudflare Quick Tunnel.
- Keep Render runtime RAM `< 150MB`: zero `torch`, `sentence-transformers`, `numpy`, or `langchain` dependencies; pure-Python `math` BM25 + cosine similarity.
- Server-side pricing authority: `POST /api/orders` computes `subtotal`, `discount`, `standard_fee` (`45000`, waived at `>= 2000000` or `FREESHIP`), `crate_fee` (`120000` when `shipping_method == 'crate'`), and `total` strictly from DB records.
- Rate limits: `/api/chat` (`15 req/min/IP`, `message <= 500 chars`, `history <= 6` turns), `/api/orders` (`10 req/min/IP`).
- Admin authentication: `username == "admin"`, password from `ADMIN_PASSWORD` env (dev default `truclam2026`), HMAC-SHA256 Bearer token (24h TTL).
- Preserve `file://` backward compatibility on the 4 original pages (`index.html`, `shop.html`, `product.html`, `checkout.html`) via `js/api.js` protocol detection + `data.js` fallback.
- Never commit secrets (`.env` in `.gitignore`; commit `.env.example`).

## Review Focus

1. **Render/Neon `postgres://` URL normalization** → `backend/database.py` must rewrite `postgres://` and `postgresql://` to `postgresql+psycopg://` automatically while preserving SQLite local URLs. (Pinned in Task 1)
2. **Client-side price tampering & stock oversell/refund** → `POST /api/orders` must ignore client prices, reject `qty > stock` with HTTP 400 Vietnamese error, deduct stock transactionally, and `PATCH /api/admin/orders/{code}` must restore/re-deduct stock cleanly on `cancelled` transitions. (Pinned in Tasks 2 & 3)
3. **SSRF protection on runtime `ollama_base_url`** → `PATCH /api/admin/ai-settings` must allow ONLY `http://localhost:*`, `http://127.0.0.1:*`, `https://*.trycloudflare.com`, or `""`, rejecting internal metadata IPs and arbitrary domains with HTTP 400. (Pinned in Task 3)
4. **Dead Ollama tunnel fast-fail circuit breaker** → `backend/rag/generator.py` must fail unreachable Ollama in `<= 3s`, open a 60s circuit breaker so subsequent chats fall back to Groq or `rag_only` in `< 200ms`, and never return HTTP 500. (Pinned in Task 5)
5. **Budget & out-of-catalog RAG honesty** → queries like *"quà dưới 300k"* or *"ghế sofa da"* must respect extracted price bounds, never mislabel a `4.200.000₫` lamp as under `300k`, and respond politely without hallucinating non-existent products. (Pinned in Tasks 4 & 5)

---

### Task 1: Backend Foundation, Config, 6-Table Schema & Idempotent Seeder

**Files:**
- Create: `requirements.txt`, `.env.example`, `.gitignore`
- Create: `backend/__init__.py`, `backend/config.py`, `backend/database.py`, `backend/models.py`, `backend/seed.py`
- Test: `tests/test_db_seed.py`

**Interfaces:**
- Produces:
  - `backend.config.Settings` & `get_settings() -> Settings` (`DATABASE_URL`, `ADMIN_PASSWORD`, `SECRET_KEY`, `LLM_PROVIDER`, `OLLAMA_BASE_URL`, `OLLAMA_CHAT_MODEL`, `OLLAMA_EMBED_MODEL`, `GROQ_API_KEY`, `GROQ_MODEL`)
  - `backend.database`: `normalize_database_url(url: str) -> str`, `Base`, `engine`, `SessionLocal`, `get_db()`, `init_db()`
  - `backend.models`: `Category`, `Product`, `Voucher`, `Order`, `ChatLog`, `AppSetting`
  - `backend.seed.seed_database(db: Session) -> dict` (idempotent; seeds 5 categories, 12 products with `spaces_json`, 2 vouchers, 3 sample orders `TL-2026-1001..1003`)

- [ ] **Step 1: Create `requirements.txt`, `.env.example`, `.gitignore` and install dependencies into `.venv`**
  Include `fastapi`, `uvicorn[standard]`, `sqlalchemy>=2.0`, `pydantic>=2.0`, `httpx`, `psycopg[binary]`, `python-dotenv`, `pytest`. Create local `.venv` (git-ignored) and install requirements.

- [ ] **Step 2: Write failing tests in `tests/test_db_seed.py`**
  Test `normalize_database_url` (`postgres://...` → `postgresql+psycopg://...`, `postgresql://...` → `postgresql+psycopg://...`, `sqlite:///...` unchanged), `seed_database` populates exact counts (5 categories, 12 products, 2 vouchers, 3 sample orders), and calling `seed_database` twice is idempotent (counts remain unchanged).

- [ ] **Step 3: Run `pytest tests/test_db_seed.py -v` to verify RED**
  Expected: FAIL with `ModuleNotFoundError: No module named 'backend'`

- [ ] **Step 4: Implement `backend/config.py`, `backend/database.py`, `backend/models.py`, `backend/seed.py`**
  Extract all 12 products, 5 categories, 4 finishes, lookbook hotspots, and testimonials consistently with `js/data.js`, adding `spaces_json` tags (`phong-khach`, `ban-an`, `phong-ngu`, `qua-tang`, `van-phong`) and `stock=15` defaults.

- [ ] **Step 5: Run `pytest tests/test_db_seed.py -v` to verify GREEN and commit**
  Expected: All tests PASS.

---

### Task 2: Server-Side Pricing Service, Catalog & Order APIs

**Files:**
- Create: `backend/schemas.py`, `backend/services/__init__.py`, `backend/services/pricing.py`
- Create: `backend/routers/__init__.py`, `backend/routers/catalog.py`, `backend/routers/orders.py`
- Create: `backend/rate_limit.py`, `backend/main.py`
- Test: `tests/test_pricing_orders.py`

**Interfaces:**
- Consumes: `backend.models`, `backend.database`, `backend.seed`.
- Produces:
  - `backend.services.pricing.calculate_order_totals(db, items, shipping_method, voucher_code) -> dict`
  - `backend.rate_limit.RateLimiter(max_requests: int, window_seconds: int)`
  - FastAPI routes: `GET /api/health`, `GET /api/catalog`, `GET /api/products`, `GET /api/products/{product_id}`, `POST /api/vouchers/validate`, `POST /api/orders`, `GET /api/orders/track`

- [ ] **Step 1: Write failing tests in `tests/test_pricing_orders.py`**
  Use FastAPI `TestClient` against an isolated in-memory/temp SQLite DB to assert:
  - `GET /api/catalog` returns 5 categories, 4 finishes, 12 products.
  - `GET /api/products?category=den-dieu-khac&max_price=3500000` returns 2 lamps; `?tag=gioi-han` returns 2 limited items.
  - `POST /api/orders` computes exact variant price from DB (ignoring tampered client fields), applies `TRUCLAM10` (10%) and `FREESHIP` (waives `45000` standard fee only, keeps `120000` crate fee), rejects `qty > stock` with HTTP 400, deducts `products.stock`, and generates `TL-2026-XXXX`.
  - `GET /api/orders/track?code=<order_code>` returns status, items, totals, and masked phone (`***`) + masked address; unknown code returns 404.

- [ ] **Step 2: Run `pytest tests/test_pricing_orders.py -v` to verify RED**
  Expected: FAIL (`ModuleNotFoundError` / 404).

- [ ] **Step 3: Implement `schemas.py`, `services/pricing.py`, `rate_limit.py`, `routers/catalog.py`, `routers/orders.py`, and initial `main.py`**

- [ ] **Step 4: Run `pytest tests/test_pricing_orders.py -v` to verify GREEN and commit**
  Expected: All tests PASS.

---

### Task 3: Admin Auth & Admin CRUD / AI-Settings APIs

**Files:**
- Create: `backend/auth.py`, `backend/routers/admin.py`
- Modify: `backend/main.py` (register `admin.router`)
- Test: `tests/test_admin_api.py`

**Interfaces:**
- Consumes: `backend.config`, `backend.models`, `backend.database`, `backend.schemas`.
- Produces:
  - `backend.auth`: `create_admin_token(secret: str) -> str`, `require_admin(authorization: str) -> str`
  - `backend.routers.admin.validate_ollama_url(url: str) -> str` (SSRF whitelist)
  - `backend.routers.admin.set_reindex_callback(fn: Callable)` (hook wired by Task 5)
  - FastAPI routes: `POST /api/admin/login`, `GET /api/admin/stats`, `GET /api/admin/orders`, `PATCH /api/admin/orders/{order_code}`, `GET/POST/PATCH/DELETE /api/admin/products`, `GET /api/admin/chat-logs`, `GET/PATCH /api/admin/ai-settings`

- [ ] **Step 1: Write failing tests in `tests/test_admin_api.py`**
  Test:
  - Unauthenticated request to `/api/admin/stats` returns 401; wrong password returns 401; valid login returns Bearer token.
  - `PATCH /api/admin/orders/{code}` switching `pending -> cancelled` restores `products.stock`, and `cancelled -> crafting` re-deducts `products.stock`.
  - `POST /api/admin/products` creates a product with preset image + sensible variant defaults; `PATCH` updates price/stock; `DELETE` soft-deletes (`is_active=False`) so `/api/catalog` hides it while historical orders remain intact.
  - `PATCH /api/admin/ai-settings` accepts `http://127.0.0.1:11434`, `https://demo-abc.trycloudflare.com`, `""`, and rejects `http://169.254.169.254/latest/meta-data` and `https://evil.example.com` with HTTP 400 (Review Focus #3).

- [ ] **Step 2: Run `pytest tests/test_admin_api.py -v` to verify RED**
  Expected: FAIL.

- [ ] **Step 3: Implement `backend/auth.py`, `backend/routers/admin.py`, and mount in `backend/main.py`**

- [ ] **Step 4: Run `pytest tests/test_admin_api.py -v` to verify GREEN and commit**
  Expected: All tests PASS.

---

### Task 4: Decor Knowledge Base & Hybrid RAG Indexer / Retriever

**Files:**
- Create: `backend/knowledge/decor_guide.json`
- Create: `backend/rag/__init__.py`, `backend/rag/indexer.py`, `backend/rag/retriever.py`
- Test: `tests/test_rag_retrieval.py`

**Interfaces:**
- Consumes: `backend.models.Product`, `backend/knowledge/decor_guide.json`.
- Produces:
  - `backend.rag.indexer.RAGIndex`: `build_from_db(db, ollama_url=None, embed_model=None)`, `chunks`, `product_chunks`, `guide_chunks`, `has_vectors`
  - `backend.rag.retriever`:
    - `normalize_vi(text: str) -> str`
    - `parse_query_constraints(query: str) -> dict` (`min_price`, `max_price`, `category_hints`, `space_hints`)
    - `retrieve(query: str, index: RAGIndex, ollama_url=None, embed_model=None) -> dict` (`products`, `guides`, `sources`, `constraints`, `retrieval_mode`)

- [ ] **Step 1: Write failing tests in `tests/test_rag_retrieval.py`**
  Test:
  - `parse_query_constraints("Tìm quà tân gia dưới 2 triệu")` extracts `max_price=2000000`, `space_hints` includes `"qua-tang"`.
  - `parse_query_constraints("Đèn thả phòng khách từ 3 đến 5 triệu")` extracts `min_price=3000000`, `max_price=5000000`, `category_hints` includes `"den-dieu-khac"`.
  - `retrieve("quà tân gia dưới 2 triệu", index)` returns only products with `price <= 2000000` (e.g., `khay-tinh-tam`, `binh-luc-binh`, `gio-an-nhien`, `bat-hoang-hon`) and includes the gift decor guide.
  - `retrieve("quà dưới 300k", index)` returns `products == []` (Review Focus #5: never mislabels expensive items as under 300k).
  - `retrieve("cách bảo quản đèn tre chống ẩm", index)` surfaces the care guide chunk.
  - Cosine similarity hybrid boost works when mocked chunk vectors + query vector are supplied.

- [ ] **Step 2: Run `pytest tests/test_rag_retrieval.py -v` to verify RED**
  Expected: FAIL.

- [ ] **Step 3: Author `backend/knowledge/decor_guide.json` (6 Vietnamese guides) and implement `backend/rag/indexer.py` & `backend/rag/retriever.py`**

- [ ] **Step 4: Run `pytest tests/test_rag_retrieval.py -v` to verify GREEN and commit**
  Expected: All tests PASS.

---

### Task 5: Grounded LLM Generator, Circuit Breaker, Chat API & Static Serving

**Files:**
- Create: `backend/rag/generator.py`, `backend/routers/chat.py`
- Modify: `backend/main.py` (lifespan DB seed + RAG index build, wire admin re-index callback, mount `chat.router`, mount static `/assets`, `/css`, `/js` and HTML pages)
- Test: `tests/test_rag_chat.py`

**Interfaces:**
- Consumes: `backend.rag.indexer`, `backend.rag.retriever`, `backend.models.ChatLog`, `backend.models.AppSetting`, `backend.rate_limit`.
- Produces:
  - `backend.rag.generator.generate_rag_reply(message, history, retrieval, settings_override) -> dict` (`reply`, `provider_used`)
  - FastAPI route: `POST /api/chat` → `{ reply, products, sources, provider_used, retrieval_mode }`
  - Static storefront serving on `/` (`index.html`), `/shop.html`, `/product.html`, `/checkout.html`, `/track.html`, `/admin.html`.

- [ ] **Step 1: Write failing tests in `tests/test_rag_chat.py`**
  Test:
  - `POST /api/chat` with `message="Tư vấn đèn phòng khách tầm 4 triệu"` returns 200, non-empty Vietnamese `reply`, real `products` array containing `den-van-may`, non-empty `sources`, and persists a row in `chat_logs`.
  - When `ollama` fails (simulated connection error), circuit breaker trips and falls back immediately to `rag_only` (status 200, never 500; second request skips Ollama call while breaker is open — Review Focus #4).
  - Out-of-budget query `"quà dưới 300k"` returns honest reply explaining no product exists in that price range and `products == []` (Review Focus #5).
  - Empty message or `> 500` chars returns HTTP 422; exceeding 15 req/min returns HTTP 429.
  - `GET /` serves `index.html` with HTTP 200.

- [ ] **Step 2: Run `pytest tests/test_rag_chat.py -v` to verify RED**
  Expected: FAIL.

- [ ] **Step 3: Implement `backend/rag/generator.py`, `backend/routers/chat.py`, and finalize `backend/main.py` lifespan & static routes**

- [ ] **Step 4: Run `pytest -v` (full backend suite) to verify GREEN and commit**
  Expected: All backend tests PASS.

---

### Task 6: Frontend API Bridge, Out-of-Stock UX & Floating RAG Chatbot Widget

**Files:**
- Create: `js/api.js`, `css/chatbot.css`, `js/chatbot.js`
- Modify: `js/ui.js`, `js/shop.js`, `js/product.js`, `js/checkout.js`, `index.html`, `shop.html`, `product.html`, `checkout.html`, `tests/validate_html.py`

**Interfaces:**
- Consumes: `GET /api/catalog`, `POST /api/vouchers/validate`, `POST /api/orders`, `POST /api/chat`, `window.TrucLam.Store`, `window.TrucLam.UI`.
- Produces:
  - `window.TrucLam.API`: `isHTTP()`, `loadCatalog()`, `validateVoucher(payload)`, `createOrder(payload)`, `trackOrder(code)`, `sendChat(payload)`
  - `window.TrucLam.Chatbot.init()`: renders floating launcher & drawer synced to `tokens.css` with 4 quick-prompt chips, product cards (`+ Giỏ hàng`), and RAG source/provider badge.

- [ ] **Step 1: Update `tests/validate_html.py` to require `js/api.js`, `js/chatbot.js`, `css/chatbot.css` on storefront pages and exempt the 4 HTTP API client files from the zero-`fetch` rule (RED)**
  Run `python3 tests/validate_html.py index.html shop.html product.html checkout.html` and confirm RED.

- [ ] **Step 2: Implement `js/api.js`, `css/chatbot.css`, and `js/chatbot.js`**
  Ensure all user/AI strings rendered into the chat DOM use `Store.escapeHTML` or `textContent` (XSS-safe), and product cards inside chat invoke `Store.addToCart` + `UI.openCart()`.

- [ ] **Step 3: Connect `js/ui.js`, `js/shop.js`, `js/product.js`, `js/checkout.js` and the 4 HTML pages to `API` & `Chatbot`**
  - Hydrate `DATA` from `/api/catalog` on HTTP while falling back cleanly to `data.js` on `file://`.
  - Render `"Tạm hết hàng"` disabled state when `product.stock === 0`.
  - Route `checkout.html` voucher checks & order submission through `/api/vouchers/validate` and `/api/orders` (keeping local fallback on `file://`), and add a *"Tra cứu trạng thái đơn"* link (`track.html?code=...`) on the confirmation card.

- [ ] **Step 4: Run all frontend validators + backend `pytest` to verify GREEN and commit**
  Expected: All static validators + `pytest` PASS.

---

### Task 7: Order Tracking (`track.html`) & Admin Dashboard (`admin.html`)

**Files:**
- Create: `track.html`, `js/track.js`, `admin.html`, `js/admin.js`
- Modify: `js/ui.js` (add *"Tra cứu đơn"* nav link & Footer links to `track.html`, `admin.html`, `/docs`), `tests/validate_html.py`

**Interfaces:**
- Consumes: `GET /api/orders/track`, `POST /api/admin/login`, `GET /api/admin/stats`, `GET/PATCH /api/admin/orders`, `GET/POST/PATCH/DELETE /api/admin/products`, `GET /api/admin/chat-logs`, `GET/PATCH /api/admin/ai-settings`.

- [ ] **Step 1: Extend `tests/validate_html.py` with `track.html` and `admin.html` specs and verify RED**

- [ ] **Step 2: Build `track.html` & `js/track.js`**
  Reads `?code=` automatically or accepts manual order code entry; displays 4-step status timeline (`pending` → `crafting` → `shipping` → `completed`, plus `cancelled` state), masked customer info, itemized products, and totals.

- [ ] **Step 3: Build `admin.html` & `js/admin.js`**
  Clean editorial login screen (with demo account hint `admin / truclam2026`), 4 KPI stat cards, and 4 tabs:
  1. **Đơn hàng:** filterable table with 1-click status selector (`PATCH /api/admin/orders/{code}`).
  2. **Sản phẩm:** table showing price, stock, active toggle, streamlined Add/Edit modal (12 bundled `assets/images/prod-*.jpg` presets or `https://` URL), and soft delete.
  3. **Nhật ký Chatbot RAG:** last 30 queries with retrieved sources, provider badge, and latency.
  4. **Cài đặt AI / Tunnel:** edit `ollama_base_url` (Cloudflare Tunnel URL) & `llm_provider`, button *"Lưu & Đồng bộ Vector RAG"*, live health status indicator.

- [ ] **Step 4: Run full `validate_html.py` across all 6 HTML pages + `pytest` to verify GREEN and commit**

---

### Task 8: Zero-Cost Deployment Blueprint (`render.yaml`, `DEPLOY.md`) & Full End-to-End Browser QA

**Files:**
- Create: `render.yaml`, `DEPLOY.md`

- [ ] **Step 1: Create `render.yaml` and `DEPLOY.md`**
  - `render.yaml`: Render Free Python web service blueprint (`buildCommand: pip install -r requirements.txt`, `startCommand: uvicorn backend.main:app --host 0.0.0.0 --port $PORT`, `healthCheckPath: /api/health`, env var placeholders).
  - `DEPLOY.md`: Concise step-by-step Vietnamese deployment & live-presentation playbook:
    1. Tạo Neon PostgreSQL Free (0₫, không cần thẻ) & copy `DATABASE_URL`.
    2. Push repo lên GitHub & deploy 1-click lên Render Free (0₫) + gắn `ADMIN_PASSWORD`, `SECRET_KEY`, optional `GROQ_API_KEY`.
    3. Cài & chạy Ollama Local AI trên laptop RTX 4060 (`ollama pull qwen2.5:7b && ollama pull bge-m3`).
    4. Mở `cloudflared tunnel --url http://localhost:11434`, dán URL vào `admin.html` → tab *Cài đặt AI* → bấm *Lưu & Đồng bộ Vector RAG* trước khi thuyết trình.
    5. Mẹo giữ Render thức bằng UptimeRobot Free (ping `/api/health` mỗi 14 phút).

- [ ] **Step 2: Run full automated suite (`pytest -v` + all 5 frontend validators)**
  Expected: 100% PASS with zero warnings/errors.

- [ ] **Step 3: Live End-to-End Browser QA on `uvicorn backend.main:app`**
  Start local FastAPI server (`http://127.0.0.1:8000`) and run `browser` subagent verifying:
  1. `GET /docs` Swagger UI renders cleanly.
  2. Home/Shop load catalog dynamically from `/api/catalog` with 0 console errors.
  3. Open Floating Chatbot Widget → send *"Quà tân gia dưới 2 triệu"* → receive grounded Vietnamese reply + clickable real product cards + RAG badge → click `+ Giỏ hàng` inside chat card.
  4. Complete Checkout (`checkout.html`) via `POST /api/orders` → get real DB order `TL-2026-XXXX` → click to `track.html?code=...` → verify status `Chờ xác nhận`.
  5. Log in to `admin.html` (`admin` / `truclam2026`) → verify stats & chat log recorded → change that order's status to `Đang giao` → refresh `track.html` and verify status updated live!
  6. Test adding/editing a product in Admin and confirm it reflects on `shop.html` and in Chatbot RAG.

- [ ] **Step 4: Commit `render.yaml` and `DEPLOY.md`**
