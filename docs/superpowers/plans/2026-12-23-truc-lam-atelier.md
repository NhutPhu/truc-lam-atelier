# TRÚC LÂM Atelier — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the complete multi-page HTML/CSS/JS frontend e-commerce storefront for **TRÚC LÂM Atelier** (luxury Vietnamese artisanal bamboo & rattan decor) with bespoke AI-generated studio imagery and persistent `localStorage` shopping flows.

**Architecture:** Four standalone HTML pages (`index.html`, `shop.html`, `product.html`, `checkout.html`) sharing a layered CSS design system (`tokens.css`, `base.css`, `layout.css`, `pages.css`) and modular vanilla JS files under `window.TrucLam` (`data.js`, `store.js`, `ui.js`, plus page scripts). All scripts use `<script defer>` with no local `fetch()` calls so the site works identically over `http://localhost` and `file://`.

**Tech Stack:** HTML5, CSS3 (Custom Properties, Grid, Flexbox), Vanilla JavaScript (ES6+), Google Fonts (`Cormorant Garamond`, `Be Vietnam Pro`), inline minimalist SVGs, `image-generator` (15 cohesive studio/editorial images), Python 3 (asset/structure validation + local HTTP server), Browser subagent (end-to-end visual & interactive QA).

**Spec:** `/home/finn/.gemini/antigravity/brain/e6125e7b-46b0-4ca2-9997-ddbd8657266c/truc-lam-atelier-design.md`

## Global Constraints

- Project directory: `/home/finn/.gemini/antigravity/scratch/truc-lam-atelier/`.
- Zero external JS/CSS frameworks, zero build step, zero external icon CDN (inline SVGs only).
- Must work both over `http://localhost` and `file://` (no local `fetch()` for JSON).
- Language: Vietnamese throughout; currency formatted in VND (`2.450.000₫`) using `tabular-nums`.
- Exact design tokens: Canvas `#F7F3EC`, Surface `#EFE9DE` / `#FFFDF9`, Ink `#1D1B18`, Muted `#5C564D`, Border `rgba(29, 27, 24, 0.12)`, Primary Accent `#8C5A32` (hover `#704523`), Secondary Accent `#3B5242`, Error `#A84432`.
- Exact typography: `Cormorant Garamond` (display/headings) + `Be Vietnam Pro` (body/UI/prices).
- Free shipping threshold: `2.000.000₫`; standard shipping below threshold: `45.000₫`; protective wooden crate add-on: `+120.000₫`.
- Exact test voucher codes: `TRUCLAM10` (10% off subtotal) and `FREESHIP` (waives `45.000₫` standard shipping fee).
- Responsive across Desktop (`1440px`), Tablet (`768px`), Mobile (`375px`), WCAG AA contrast, `Esc` closes drawers/modals/lightbox, respects `prefers-reduced-motion`.

## Review Focus

1. **Corrupted or blocked `localStorage`** → `Store` must catch parse/quota errors and degrade to in-memory state without breaking rendering. (Pinned in Task 3)
2. **Invalid/missing URL params (`?id=unknown` on `product.html`, `?category=unknown` on `shop.html`)** → must fall back gracefully to the first product or all products without throwing. (Pinned in Tasks 5 & 6)
3. **Variant-aware cart identity (`id + size + finish`)** → adding the same product with different size/finish must create distinct cart lines with correct size-adjusted unit prices; adding the exact same variant increments quantity. (Pinned in Task 3 & Task 6)
4. **Voucher & shipping edge cases on `checkout.html`** → case-insensitive trimmed code matching (`" truclam10 "`), `FREESHIP` waives standard shipping only (crate fee remains explicit), invalid voucher displays Vietnamese error, total never drops below `0₫`. (Pinned in Task 7)
5. **XSS-safe rendering of user inputs & zero broken assets** → search queries, filter chips, and checkout customer info must be escaped or inserted via `textContent`; all 15 referenced images must exist and load with `naturalWidth > 0`. (Pinned in Tasks 1, 5, 7)

---

### Task 1: Project Scaffolding, 15 Bespoke Visual Assets & Catalog Data (`js/data.js`)

**Files:**
- Create: `/home/finn/.gemini/antigravity/scratch/truc-lam-atelier/assets/images/*.png` (15 images)
- Create: `/home/finn/.gemini/antigravity/scratch/truc-lam-atelier/js/data.js`
- Create: `/home/finn/.gemini/antigravity/scratch/truc-lam-atelier/tests/validate_data.py`

**Interfaces:**
- Produces: `window.TrucLam.DATA` containing:
  - `CATEGORIES`: array of 5 objects `{ slug, name, shortName, tagline, image }` (`den-dieu-khac`, `binh-tuong-tre`, `khay-tra-ban-an`, `tranh-decor-tuong`, `gio-don-noi-that`)
  - `FINISHES`: array of 4 objects `{ id, name, hex }` (`tu-nhien`, `hun-mat-ong`, `hun-nau-tram`, `phoi-son-mai`)
  - `PRODUCTS`: array of 12 objects `{ id, sku, name, category, price, badge, isFeatured, rating, reviewCount, shortDesc, story, artisan, village, craftHours, material, dimensions, weight, care, image, gallery, finishes, sizes: [{ label, priceDelta, dimensions }] }`
  - `LOOKBOOK_HOTSPOTS`: array of 4 objects `{ id, productId, xPercent, yPercent, label }`
  - `VOUCHERS`: `{ TRUCLAM10: { type: 'percent', value: 10, label }, FREESHIP: { type: 'freeship', label } }`
  - `TESTIMONIALS`: array of 3 objects `{ quote, author, role, location }`

- [ ] **Step 1: Initialize project directories and git repo**
  Create `/home/finn/.gemini/antigravity/scratch/truc-lam-atelier/{assets/images,css,js,tests}` and run `git init`.

- [ ] **Step 2: Generate 15 cohesive luxury studio/editorial images via `image-generator`**
  Generate in parallel batches (consistent warm limewash/plaster `#F7F3EC` lighting, architectural editorial style, zero text/watermarks):
  - Editorial (3): `hero-interior.png` (16:9), `lookbook-living.png` (16:9), `craft-artisan.png` (4:3)
  - Products (12, portrait 4:5): `prod-den-van-may.png`, `prod-den-anh-truc.png`, `prod-den-ken-sang.png`, `prod-binh-luc-binh.png`, `prod-tuong-dong-chay.png`, `prod-binh-dong-giao.png`, `prod-khay-tinh-tam.png`, `prod-bat-hoang-hon.png`, `prod-dia-nhat-nguyet.png`, `prod-tranh-song-lua.png`, `prod-don-phu-vinh.png`, `prod-gio-an-nhien.png`.

- [ ] **Step 3: Write `tests/validate_data.py`**
  Python validator that parses `js/data.js`, verifies 5 categories, 4 finishes, 12 unique product IDs/SKUs matching the spec names and base prices, 4 valid lookbook hotspots, 2 vouchers (`TRUCLAM10`, `FREESHIP`), and asserts every referenced image path exists on disk and is > 10KB.

- [ ] **Step 4: Implement `js/data.js`**
  Author complete `window.TrucLam.DATA` with authentic Vietnamese editorial descriptions, craft hours, village provenance (Phú Vinh, Tăng Tiến, Bao La, Xuân Lai), size variants with `priceDelta`, and finish options.

- [ ] **Step 5: Run `python3 tests/validate_data.py` and commit**
  Expected: `PASS: All 15 images and 12 catalog products validated.`

---

### Task 2: Layered CSS Design System (`tokens.css`, `base.css`, `layout.css`, `pages.css`)

**Files:**
- Create: `css/tokens.css`
- Create: `css/base.css`
- Create: `css/layout.css`
- Create: `css/pages.css`

**Interfaces:**
- Produces: CSS custom properties (`--bg-canvas`, `--bg-surface`, `--bg-card`, `--ink-primary`, `--ink-secondary`, `--border-subtle`, `--accent-primary`, `--accent-primary-hover`, `--accent-secondary`, `--status-error`, `--font-display`, `--font-body`), component styles for header, drawers, search overlay, product cards (`4:5`), lightbox, accordions, hotspots, checkout layout, and responsive breakpoints (`<= 1024px`, `<= 768px`, `<= 480px`).

- [ ] **Step 1: Implement `css/tokens.css`**
  Define exact spec colors, typography scales (`clamp()`), spacing rhythm, border radii (`2px–4px`, pill chips), elevation shadows, z-index layers, and motion easings (`cubic-bezier(0.22, 1, 0.36, 1)`).

- [ ] **Step 2: Implement `css/base.css`**
  Modern CSS reset, `Cormorant Garamond` / `Be Vietnam Pro` typography hierarchy, `.price` (`tabular-nums`), button system (`.btn-primary`, `.btn-secondary`, `.btn-ghost`, `.btn-icon`), form inputs/errors, scroll-reveal states (`.reveal`, `.is-visible`), focus-visible WCAG rings, `@media (prefers-reduced-motion: reduce)`.

- [ ] **Step 3: Implement `css/layout.css`**
  Announcement bar, sticky header (transparent-to-blurred transition on scroll), mobile nav drawer, slide-over Cart & Wishlist drawers with backdrop, freeship progress bar, full-width Search Overlay, product card hover zoom + quick actions, toast stack, 4-column architectural footer.

- [ ] **Step 4: Implement `css/pages.css`**
  Page-specific styles for:
  - Home: split/full-bleed hero, 5-category asymmetric bento grid, featured tabs, interactive lookbook with pulsing hotspots & floating card, 3-step craft story, testimonials.
  - Shop: banner, filter sidebar + mobile filter drawer, active filter chips, toolbar, 3-column grid, empty state.
  - Product: breadcrumb, gallery + thumbnails + lightbox modal, sticky purchase column, finish color swatches, size pills, quantity stepper, accordions, related grid.
  - Checkout: 2-column form/summary, radio cards for shipping & payment, bank transfer QR card, voucher box, order confirmation card.

- [ ] **Step 5: Verify CSS syntax (balanced braces, no missing token references) via Python check and commit**

---

### Task 3: Persistent Store (`js/store.js`) & Global UI Engine (`js/ui.js`)

**Files:**
- Create: `js/store.js`
- Create: `js/ui.js`

**Interfaces:**
- Consumes: `window.TrucLam.DATA` from `js/data.js`.
- Produces:
  - `window.TrucLam.Store`:
    - `formatVND(amount: number): string`
    - `escapeHTML(str: string): string`
    - `getCart(): CartItem[]`, `addToCart({ productId, sizeLabel, finishId, qty }): void`, `updateCartQty(key: string, delta: number): void`, `removeFromCart(key: string): void`, `clearCart(): void`, `getCartCount(): number`, `getCartSubtotal(): number`, `getFreeshipProgress(): { threshold, current, remaining, percent, unlocked }`
    - `getWishlist(): string[]`, `toggleWishlist(productId: string): boolean`, `isWishlisted(productId: string): boolean`
    - `saveLastOrder(order: Object): void`, `getLastOrder(): Object | null`
    - `subscribe(fn: Function): Function`
  - `window.TrucLam.UI`:
    - `init(activeNav: string): void`
    - `renderProductCard(product: Product): string`
    - `openCart(): void`, `closeAllOverlays(): void`, `showToast(message: string, type?: 'success' | 'info' | 'error'): void`

- [ ] **Step 1: Implement `js/store.js`**
  Implement `window.TrucLam.Store` with safe `localStorage` read/write (try/catch fallback to memory on parse error or blocked storage), variant composite key `${productId}__${sizeLabel}__${finishId}`, dynamic unit price lookup (`basePrice + size.priceDelta`), and `FREESHIP_THRESHOLD = 2000000`.

- [ ] **Step 2: Implement `js/ui.js`**
  Render shared Announcement Bar, Header, Mobile Nav, Cart Drawer, Wishlist Drawer, Live Search Overlay, Footer (with interactive newsletter form), and Toast container into `#site-header`, `#site-footer`, `#site-overlays`. Wire delegated events for `.js-quick-add`, `.js-wishlist-toggle`, cart qty +/-, remove, `Esc` key handler, and sticky header scroll observer. Escape all user strings via `Store.escapeHTML`.

- [ ] **Step 3: Commit `js/store.js` and `js/ui.js`**

---

### Task 4: Trang Chủ Editorial Gallery (`index.html`, `js/home.js`)

**Files:**
- Create: `index.html`
- Create: `js/home.js`

**Interfaces:**
- Consumes: `window.TrucLam.DATA`, `window.TrucLam.Store`, `window.TrucLam.UI`.

- [ ] **Step 1: Build `index.html`**
  Semantic HTML5 with Google Fonts preconnect, meta tags, `#site-header`, Hero editorial section, 5-category Bento Grid container, Featured Masterpieces section with filter tabs, Interactive Living Room Lookbook stage (`assets/images/lookbook-living.png`), 3-step Craftsmanship Story (`#craft-story` with `assets/images/craft-artisan.png`), Testimonials section, `#site-footer`, `#site-overlays`, and `<script defer>` tags (`data.js`, `store.js`, `ui.js`, `home.js`).

- [ ] **Step 2: Implement `js/home.js`**
  Call `UI.init('home')`. Render the 5-category Bento Grid linking to `shop.html?category=<slug>`. Render 8 featured products with live category tab filtering. Render interactive Lookbook hotspots from `DATA.LOOKBOOK_HOTSPOTS` — clicking a hotspot highlights it and displays a floating product card with price, "Xem tác phẩm" (`product.html?id=...`), and "Thêm vào giỏ" button; clicking outside closes the card. Initialize `IntersectionObserver` scroll-reveal animations.

- [ ] **Step 3: Commit `index.html` and `js/home.js`**

---

### Task 5: Cửa Hàng & Bộ Lọc (`shop.html`, `js/shop.js`)

**Files:**
- Create: `shop.html`
- Create: `js/shop.js`

**Interfaces:**
- Consumes: `window.TrucLam.DATA`, `window.TrucLam.Store`, `window.TrucLam.UI`.

- [ ] **Step 1: Build `shop.html`**
  Dynamic page banner, desktop sidebar + mobile collapsible filter drawer (Categories with counts, Price ranges, Bamboo Finishes with swatches), toolbar (live search input, result count, sort dropdown, mobile filter trigger), active filter chips bar, product grid (`#shop-grid`), empty state with reset button, shared header/footer/overlays, and scripts.

- [ ] **Step 2: Implement `js/shop.js`**
  Call `UI.init('shop')`. Parse `?category=`, `?search=`, `?tag=` safely (ignore unknown category slug gracefully and fall back to `all`). Filter 12 products across category + price bracket (`under-1.5`, `1.5-3.5`, `3.5-6`, `over-6`) + finish + search query (accent-friendly case-insensitive match on name/shortDesc/material/village) + sort (`featured`, `newest`, `price-asc`, `price-desc`). Render active filter chips with XSS-safe labels and individual removal + "Xóa tất cả bộ lọc". Keep URL query synced via `history.replaceState`.

- [ ] **Step 3: Commit `shop.html` and `js/shop.js`**

---

### Task 6: Chi Tiết Sản Phẩm (`product.html`, `js/product.js`)

**Files:**
- Create: `product.html`
- Create: `js/product.js`

**Interfaces:**
- Consumes: `window.TrucLam.DATA`, `window.TrucLam.Store`, `window.TrucLam.UI`.

- [ ] **Step 1: Build `product.html`**
  Breadcrumb, 2-column detail layout (Left: main 4:5 image with zoom trigger + 3 thumbnails; Right: sticky info, SKU, rating, dynamic price, finish swatches, size pills, quantity stepper, "Thêm vào giỏ hàng", "Mua ngay", Wishlist toggle, 4 Accordions), Lightbox modal, Related Products grid (4 items), shared header/footer/overlays.

- [ ] **Step 2: Implement `js/product.js`**
  Call `UI.init('shop')`. Look up `?id=` from `DATA.PRODUCTS` (fallback to `DATA.PRODUCTS[0]` if missing/invalid, updating `document.title`). Bind thumbnail switching and click-to-zoom Lightbox (`Esc` or backdrop click closes). Update displayed price and dimensions dynamically when Size changes; update selected Finish name on swatch click. Wire "Thêm vào giỏ hàng" (adds selected variant + qty, opens Cart Drawer), "Mua ngay" (adds selected variant + qty, navigates to `checkout.html`), Wishlist toggle, accessible Accordions, and 4 Related Products.

- [ ] **Step 3: Commit `product.html` and `js/product.js`**

---

### Task 7: Thanh Toán Mô Phỏng (`checkout.html`, `js/checkout.js`) & Full E2E Browser Verification

**Files:**
- Create: `checkout.html`
- Create: `js/checkout.js`
- Create: `tests/validate_html.py`

**Interfaces:**
- Consumes: `window.TrucLam.DATA`, `window.TrucLam.Store`, `window.TrucLam.UI`.

- [ ] **Step 1: Build `checkout.html`**
  Clean checkout header/breadcrumb, empty-cart state panel, 2-column checkout form (Customer Info, Shipping Options: Standard vs Wooden Crate `+120.000₫`, Payment Options: COD, Bank Transfer with inline SVG QR + bank account card, Card mock), sticky Order Summary with Voucher input + helper hint (`TRUCLAM10`, `FREESHIP`), and Order Confirmation screen (`#order-confirmation`).

- [ ] **Step 2: Implement `js/checkout.js`**
  Call `UI.init('checkout')`. Render cart items or empty-cart state. Implement voucher logic (`trim().toUpperCase()`): `TRUCLAM10` = 10% off subtotal; `FREESHIP` = waives `45.000₫` standard shipping (never waives crate add-on, clearly labeled); total clamped `>= 0`. Implement Vietnamese form validation (required fields, VN phone `^(0|\+84)[3|5|7|8|9][0-9]{8}$`, valid email). On submit: generate `TL-2026-XXXX`, save to `Store.saveLastOrder`, clear cart, render confirmation screen using `textContent` / `escapeHTML`.

- [ ] **Step 3: Run static HTML/CSS/JS integrity checks (`tests/validate_html.py`)**
  Verify all 4 HTML pages reference existing local CSS/JS files, have zero unclosed tags/duplicate IDs, and contain no `fetch(`.

- [ ] **Step 4: Live End-to-End Browser QA**
  Start local HTTP server (`python3 -m http.server 8765`), invoke `browser` subagent to verify:
  1. `index.html`: Desktop & Mobile layout, all images loaded (`naturalWidth > 0`), Lookbook hotspot click, Featured tab filter, Quick-add opens Cart Drawer.
  2. `shop.html`: Category & price filter, search input, active chips, empty state & reset, cart persistence across page navigation.
  3. `product.html?id=den-van-may`: Size variant updates price dynamically, finish swatch, gallery lightbox, "Mua ngay" routes to `checkout.html` with correct variant.
  4. `checkout.html`: Invalid form validation, apply `TRUCLAM10`, select Wooden Crate shipping, submit order → `TL-2026-XXXX` confirmation screen & cart cleared.
  5. Zero console errors / page errors across all 4 pages.

- [ ] **Step 5: Final commit after all verifications pass**
