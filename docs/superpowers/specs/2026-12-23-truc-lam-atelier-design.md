# Thiết kế Frontend: TRÚC LÂM Atelier — Thương mại điện tử Decor Tre Nứa Thủ Công Cao Cấp

**Ngày lập:** 23/12/2026  
**Thư mục dự án dự kiến:** `/home/finn/.gemini/antigravity/scratch/truc-lam-atelier/`  
**Trạng thái:** Đã rà soát kỹ thuật — Chờ người dùng phê duyệt

---

## 1. Mục tiêu & Lý do (Intent & The Why)

Xây dựng phần **frontend** cho một website thương mại điện tử chuyên bán đồ **decor tre nứa thủ công cao cấp** mang thương hiệu **TRÚC LÂM Atelier** (*Nghệ thuật tre nứa đương đại — thủ công từ làng nghề Việt*).

Website cần giải quyết đồng thời hai yêu cầu cốt lõi của chủ dự án:
1. **Gây ấn tượng thị giác ngay lập tức:** Thiết kế bắt mắt, tinh tế như một gallery nội thất / tạp chí kiến trúc, tôn vinh vẻ điêu nghệ, đường đan tinh xảo và sắc ấm tự nhiên của vật liệu tre nứa.
2. **Trải nghiệm thương mại điện tử trọn vẹn ở lớp frontend:** Khách có thể duyệt bộ sưu tập, lọc & tìm kiếm, xem chi tiết sản phẩm kèm biến thể & câu chuyện nghệ nhân, lưu yêu thích, thêm vào giỏ hàng và đi qua luồng đặt hàng mô phỏng hoàn chỉnh trước khi tích hợp backend.

---

## 2. Phạm vi: Mục tiêu, Ngoài phạm vi & Điều cần tránh

### Mục tiêu (Goals)
- Giao diện mang bản sắc thủ công mỹ nghệ Việt Nam đương đại (Editorial Warm Gallery), giàu khoảng trắng, ảnh tỉ lệ lớn, typography tương phản sắc nét.
- Hệ thống **4 trang HTML tách biệt** (`index.html`, `shop.html`, `product.html`, `checkout.html`) đồng bộ trạng thái giỏ hàng & yêu thích xuyên suốt qua `localStorage`.
- Bộ ảnh sản phẩm và ảnh không gian sống đồng nhất về ánh sáng và tông màu (tạo riêng bằng AI studio photography), không dùng ảnh placeholder sơ sài hay vỡ bố cục.
- Mã nguồn **HTML5 / CSS3 / Vanilla JS** sạch, cấu trúc module rõ ràng, dễ bàn giao nối API backend về sau.
- Responsive hoàn chỉnh (Desktop 1440px, Tablet 768px, Mobile 375px), đạt chuẩn tương phản WCAG AA, hỗ trợ bàn phím cơ bản (`Esc` đóng modal/drawer) và tôn trọng `prefers-reduced-motion`.

### Ngoài phạm vi giai đoạn này (Non-Goals)
- Không xây dựng backend, cơ sở dữ liệu, đăng nhập/đăng ký tài khoản thật hay tích hợp cổng thanh toán trực tuyến thật.
- Không xây dựng trang quản trị (Admin CMS) hay quản lý tồn kho phía máy chủ.

### Điều tuyệt đối tránh (Anti-Goals)
- Giao diện kiểu sàn TMĐT đại trà chật chội, lạm dụng nhãn giảm giá đỏ/vàng chói mắt làm mất giá trị thủ công cao cấp.
- Website tĩnh "chỉ để ngắm": nút bấm không phản hồi, giỏ hàng mất dữ liệu khi chuyển trang, bộ lọc/tìm kiếm không hoạt động thực sự.
- Lỗi CORS khiến trang không hoạt động khi mở tĩnh (không dùng `fetch()` đọc file JSON cục bộ; nạp dữ liệu qua file JS trực tiếp).

---

## 3. Ràng buộc kỹ thuật (Constraints)

- **Công nghệ:** HTML5, CSS3 (CSS Custom Properties, Grid, Flexbox), Vanilla JavaScript (không framework, không bước build `npm`).
- **Chạy trực tiếp & qua HTTP server:** Dùng script chuẩn (`<script defer src="...">`) với namespace toàn cục gọn gàng (`window.TrucLam`) để đảm bảo chạy ổn định cả khi mở qua `http://localhost` lẫn mở file tĩnh `file://`.
- **Ngôn ngữ & Đơn vị:** Tiếng Việt hoàn chỉnh, tiền tệ Việt Nam Đồng (`₫`, định dạng `2.450.000₫`).
- **Icon:** Dùng SVG inline nét mảnh đồng bộ (không phụ thuộc thư viện icon bên ngoài).
- **Fonts:** Google Fonts (`Cormorant Garamond` cho tiêu đề editorial & `Be Vietnam Pro` cho nội dung/UI/số liệu) có đầy đủ dấu tiếng Việt và có fallback hệ thống.

---

## 4. Các hướng tiếp cận đã cân nhắc (Approaches)

| Hướng | Mô tả | Đánh đổi | Kết quả |
|---|---|---|---|
| **Hướng A — Editorial Warm Gallery (Đa trang)** | Nền giấy dó ấm, 4 trang HTML tách biệt (`index`, `shop`, `product`, `checkout`) + Cart Drawer trượt nhanh, đồng bộ qua `localStorage`. | Nhiều file hơn 1 trang đơn, có chuyển trang khi đi sâu vào chi tiết/thanh toán. Đổi lại cấu trúc giống web TMĐT thật, dễ ghép backend sau này và tông sáng ấm tôn tre tự nhiên nhất. | **Đã chọn** (Người dùng chọn Hướng A) |
| **Hướng B — Warm Gallery + Interactive Lookbook (1 trang)** | Tông màu như Hướng A nhưng gộp toàn bộ lọc, chi tiết, giỏ hàng và thanh toán vào modal/drawer trên 1 trang duy nhất. | Mượt khi demo nhưng khó mở rộng URL sản phẩm / tách template cho backend về sau. | Không chọn |
| **Hướng C — Dark Luxury Exhibition (1 trang nền tối)** | Nền gỗ mun tối với hiệu ứng spotlight rọi vào đèn và tác phẩm tre. | Ấn tượng thị giác kịch tính nhưng kém thoải mái khi đọc thông số và duyệt nhiều sản phẩm TMĐT. | Không chọn |

---

## 5. Hệ thống Thiết kế Giao diện (Design System — Đề xuất của người thiết kế)

### Bảng màu (Organic Artisanal Luxury)
- **Nền chính (Giấy Dó ấm):** `#F7F3EC`
- **Nền phụ / Card (Cát nhạt & Kem sáng):** `#EFE9DE` / `#FFFDF9`
- **Chữ chính (Mực trầm):** `#1D1B18`
- **Chữ phụ (Đá trầm):** `#5C564D`
- **Viền mảnh:** `rgba(29, 27, 24, 0.12)`
- **Màu nhấn chính (Tre hun hổ phách):** `#8C5A32` (hover: `#704523`)
- **Màu nhấn phụ (Xanh rêu trúc):** `#3B5242`
- **Trạng thái cảnh báo / lỗi:** `#A84432`

### Typography & Tỉ lệ
- **Display / Tiêu đề:** `Cormorant Garamond` (weight 400, 500, 600, italic cho cụm nhấn nghệ thuật).
- **Body / UI / Giá bán:** `Be Vietnam Pro` (weight 300, 400, 500, 600), giá tiền dùng `font-variant-numeric: tabular-nums`.
- **Lưới & Khoảng trắng:** Container tối đa `1360px`, tỉ lệ ảnh sản phẩm đồng bộ `4:5` (portrait gallery) để tôn phom dáng đèn và bình tre; bo góc sắc nét (`2px–4px`).

### Chuyển động & Micro-interactions
- Header dính (sticky) tự chuyển nền từ trong suốt sang giấy dó mờ (`backdrop-filter: blur(12px)`) khi cuộn trang.
- Ảnh sản phẩm phóng chậm mượt (`scale(1.04)`, `500ms cubic-bezier(0.22, 1, 0.36, 1)`) kèm thanh thao tác nhanh (*Thêm vào giỏ* / *Xem chi tiết*).
- Hiệu ứng xuất hiện nhẹ khi cuộn trang (`IntersectionObserver`).
- Slide-over drawer mượt cho Giỏ hàng, Yêu thích và Tìm kiếm nhanh.

---

## 6. Kiến trúc Thông tin & Chi tiết 4 Trang

### Thành phần dùng chung (Shared Layout & Drawers)
1. **Announcement Bar:** Thông báo freeship toàn quốc cho đơn từ `2.000.000₫` & chế tác thủ công theo yêu cầu.
2. **Header:**
   - Trái: Menu điều hướng (*Trang chủ*, *Bộ sưu tập*, *Đèn điêu khắc*, *Làng nghề*).
   - Giữa: Wordmark `TRÚC LÂM` kèm dòng phụ `ATELIER`.
   - Phải: Nút *Tìm kiếm nhanh* (mở overlay tìm kiếm live có gợi ý sản phẩm), *Yêu thích* (mở Wishlist drawer + badge), *Giỏ hàng* (mở Cart drawer + badge). Mobile có menu trượt gọn gàng.
3. **Slide-over Cart Drawer:**
   - Thanh tiến độ miễn phí vận chuyển (tự tính còn thiếu bao nhiêu để đạt `2.000.000₫`).
   - Danh sách sản phẩm: ảnh, tên, biến thể (kích thước / màu tre), nút tăng giảm số lượng, xóa.
   - Tạm tính + CTA chính *"Tiến hành thanh toán"* (`checkout.html`) và *"Xem thêm tác phẩm"* (`shop.html`).
4. **Slide-over Wishlist Drawer:** Xem nhanh các tác phẩm đã lưu, xóa hoặc chuyển thẳng vào giỏ hàng.
5. **Toast Notification:** Thông báo nổi góc dưới phải khi thêm giỏ hàng / lưu yêu thích / sao chép mã ưu đãi.
6. **Footer 4 cột:** Giới thiệu xưởng thủ công (Làng nghề Phú Vinh, Hà Nội & Showroom TP.HCM), Danh mục sản phẩm, Chính sách bảo hành mối mọt & đóng kiện gỗ vận chuyển, Form đăng ký nhận ấn phẩm Lookbook (xác nhận tương tác ngay).

### Trang 1: `index.html` — Trang chủ Editorial Gallery
1. **Hero Section:** Bố cục toàn màn hình (hoặc split editorial tỉ lệ 55/45) với ảnh nội thất sang trọng nổi bật đèn tre điêu khắc, tiêu đề lớn serif, mô tả ngắn, 2 nút hành động (*Khám phá bộ sưu tập* → `shop.html`, *Câu chuyện nghệ nhân* → `#craft-story`), và 3 chỉ số thủ công (*Tre già 5 năm tuổi*, *100% Đan tay thủ công*, *Bảo hành 24 tháng*).
2. **5 Danh mục điêu nghệ (Editorial Bento Grid):** Hiển thị 5 dòng sản phẩm với tỉ lệ bất đối xứng bắt mắt; click chuyển sang `shop.html?category=<slug>`.
3. **Tác phẩm tuyển chọn (Featured Masterpieces):** 8 tác phẩm tiêu biểu có bộ lọc tab nhanh ngay tại trang chủ (*Tất cả*, *Đèn điêu khắc*, *Bình & Tượng*, *Trà & Bàn ăn*, *Tranh & Nội thất*).
4. **Không gian sống & Lookbook tương tác (Living Room Lookbook):** Ảnh không gian nội thất thực tế gắn **3–4 điểm hotspot** phát sáng nhẹ — bấm vào từng điểm để mở thẻ tác phẩm tương ứng ngay trên ảnh và bấm xem chi tiết / thêm vào giỏ.
5. **Câu chuyện chế tác & Làng nghề (`#craft-story`):** 3 chặng chế tác (Tuyển tre già → Hun khói & uốn nhiệt tự nhiên → Đan tay nghệ nhân) kèm ảnh cận cảnh nghệ nhân và trích dẫn từ nghệ nhân trưởng.
6. **Cảm nhận từ Kiến trúc sư & Gia chủ:** 3 đánh giá thực tế từ KTS nội thất / chủ resort boutique / gia chủ.

### Trang 2: `shop.html` — Cửa hàng & Bộ lọc
- **Header trang:** Tiêu đề động theo danh mục / từ khóa tìm kiếm đang xem (hỗ trợ URL query `?category=`, `?search=`, `?tag=`).
- **Hệ thống lọc & sắp xếp:**
  - Danh mục: Tất cả + 5 dòng sản phẩm (kèm số lượng tác phẩm).
  - Khoảng giá: Tất cả, Dưới 1.500.000₫, 1.500.000₫ – 3.500.000₫, 3.500.000₫ – 6.000.000₫, Trên 6.000.000₫.
  - Hoàn thiện tre: Tre tự nhiên sáng, Tre hun mật ong, Tre hun nâu trầm, Tre phối sơn mài.
  - Ô tìm kiếm theo tên/mô tả + sắp xếp (*Nổi bật*, *Mới nhất*, *Giá thấp đến cao*, *Giá cao đến thấp*).
  - Hiển thị các chip bộ lọc đang bật + nút *"Xóa tất cả bộ lọc"*.
- **Lưới sản phẩm (12 tác phẩm):** Thẻ sản phẩm tỉ lệ `4:5`, nhãn tinh tế (*Giới hạn*, *Bán chạy*, *Mới*), giá, nút yêu thích, nút thêm nhanh vào giỏ (dùng biến thể mặc định) và link sang `product.html?id=<slug>`.
- **Trạng thái trống:** Gợi ý xóa bộ lọc nếu không có tác phẩm khớp.

### Trang 3: `product.html` — Chi tiết tác phẩm
- Đọc `?id=<slug>` từ URL (nếu thiếu hoặc sai `id`, tự động hiển thị tác phẩm đầu tiên hoặc thông báo quay về cửa hàng).
- **Breadcrumb:** `Trang chủ / <Danh mục> / <Tên tác phẩm>`.
- **Thư viện ảnh (Cột trái):** Ảnh chính cỡ lớn hỗ trợ click mở **Lightbox phóng to**, bên dưới là 3 ảnh thu nhỏ (góc chính studio, góc phối không gian, cận cảnh chi tiết đan — tận dụng bộ ảnh được tạo đồng bộ).
- **Thông tin & Mua hàng (Cột phải sticky):**
  - Nhãn bộ sưu tập, mã sản phẩm (`TL-DEN-01`), tên tác phẩm, số sao đánh giá.
  - Giá bán cập nhật động khi người dùng đổi **Kích thước** (VD: Tiêu chuẩn / Cỡ lớn).
  - Bộ chọn **Tông hoàn thiện tre** (swatch màu trực quan) và **Kích thước**.
  - Bộ chọn số lượng, 2 nút CTA (*Thêm vào giỏ hàng* mở Cart Drawer; *Mua ngay* thêm và chuyển sang `checkout.html`), nút *Lưu yêu thích*.
  - 4 mục **Accordion**: *Thông số kích thước & Chất liệu*, *Câu chuyện nghệ nhân & Thời gian chế tác*, *Hướng dẫn bảo quản tre nứa*, *Đóng gói kiện gỗ & Giao hàng*.
- **Tác phẩm đồng điệu:** 4 sản phẩm gợi ý cùng danh mục hoặc phối hợp không gian.

### Trang 4: `checkout.html` — Thanh toán & Xác nhận mô phỏng
- **Kiểm tra giỏ trống:** Nếu giỏ chưa có món nào, hiện thông báo lịch sự kèm nút quay lại `shop.html`.
- **Cột trái — Biểu mẫu giao hàng & thanh toán:**
  - Thông tin người nhận: Họ tên, Số điện thoại (kiểm tra định dạng SĐT Việt Nam), Email, Tỉnh/Thành phố, Địa chỉ chi tiết, Ghi chú đơn hàng.
  - Phương thức vận chuyển: *Giao hàng tiêu chuẩn* (Miễn phí cho đơn ≥ `2.000.000₫`, dưới mức đó `45.000₫`) hoặc *Đóng kiện gỗ bảo vệ chuyên dụng* (`+120.000₫`, khuyến nghị cho đèn & điêu khắc lớn).
  - Phương thức thanh toán mô phỏng: *Thanh toán khi nhận hàng (COD)*, *Chuyển khoản ngân hàng (hiện hộp thông tin tài khoản + QR minh họa)*, *Thẻ nội địa / Quốc tế (minh họa)*.
  - Validate trực tiếp khi gửi, báo lỗi rõ ràng bằng tiếng Việt ngay dưới từng trường.
- **Cột phải — Tóm tắt đơn hàng:**
  - Danh sách món trong giỏ + cho phép nhập mã ưu đãi thử nghiệm: `TRUCLAM10` (giảm 10%) hoặc `FREESHIP` (miễn phí vận chuyển tiêu chuẩn), có gợi ý mã ngay bên dưới để dễ test.
  - Tạm tính, Giảm giá, Phí vận chuyển, **Tổng thanh toán**.
- **Màn hình xác nhận đặt hàng:** Khi đặt thành công, tạo mã đơn `TL-2026-XXXX`, lưu lịch sử đơn gần nhất vào `localStorage`, làm trống giỏ hàng và hiển thị thiệp xác nhận trang trọng kèm tóm tắt đơn hàng & nút quay về trang chủ.

---

## 7. Danh mục 12 Tác phẩm & Kế hoạch Hình ảnh

Toàn bộ sản phẩm trải đều trên **5 danh mục**:
1. **Đèn điêu khắc mây tre (`den-dieu-khac`) — 3 tác phẩm:**
   - *Đèn Thả Trần Xoắn Ốc "Vân Mây"* (4.200.000₫)
   - *Đèn Thả Lồng Nan Đôi "Ánh Trúc"* (3.450.000₫)
   - *Đèn Bàn Điêu Khắc "Kén Sáng"* (2.150.000₫)
2. **Bình & Tác phẩm uốn tre (`binh-tuong-tre`) — 3 tác phẩm:**
   - *Bình Hoa Uốn Sóng "Lục Bình Tre"* (1.680.000₫)
   - *Tác Phẩm Điêu Khắc Tre Xoắn "Dòng Chảy"* (5.400.000₫)
   - *Cặp Bình Cao Nan Thưa "Đông Giao"* (2.650.000₫)
3. **Khay trà & Đồ bàn ăn (`khay-tra-ban-an`) — 2 tác phẩm:**
   - *Khay Trà Tre Hun Ghép Đá "Tĩnh Tâm"* (1.450.000₫)
   - *Bộ Đĩa & Bát Tre Sơn Mài "Hoàng Hôn"* (1.890.000₫)
4. **Tranh đan nổi & Decor tường (`tranh-decor-tuong`) — 2 tác phẩm:**
   - *Bộ 5 Đĩa Tre Đan Tường "Nhật Nguyệt"* (2.950.000₫)
   - *Khung Tranh Đan Nổi 3D "Sóng Lúa"* (3.800.000₫)
5. **Giỏ & Đôn nội thất (`gio-don-noi-that`) — 2 tác phẩm:**
   - *Đôn Ngồi Đan Mắt Cáo "Phú Vinh"* (3.200.000₫)
   - *Giỏ Đựng Chăn Gối Nan Dày "An Nhiên"* (1.350.000₫)

**Kế hoạch hình ảnh (`assets/images/`):** Tạo bộ ảnh studio đồng nhất bằng `image-generator` (ánh sáng tự nhiên ấm, nền vữa vôi/giấy kem sang trọng, sắc nét từng sợi tre đan) gồm:
- 1 ảnh Hero không gian nội thất đèn tre điêu khắc.
- 1 ảnh Lookbook phòng khách decor nhiều món tre nứa.
- 1 ảnh cận cảnh nghệ nhân đan tre thủ công (phần Câu chuyện làng nghề).
- 12 ảnh studio riêng biệt cho đúng 12 tác phẩm (mỗi sản phẩm có ảnh chính độc nhất, không trùng lặp ảnh chính giữa các sản phẩm).

---

## 8. Cấu trúc Thư mục Dự kiến

```text
truc-lam-atelier/
├── index.html
├── shop.html
├── product.html
├── checkout.html
├── assets/
│   └── images/            # Bộ ảnh studio & editorial tạo riêng
├── css/
│   ├── tokens.css         # Biến màu, font, spacing, shadows
│   ├── base.css           # Reset, typography, buttons, utilities, animations
│   ├── layout.css         # Header, footer, drawers, toast, search overlay
│   └── pages.css          # Styles riêng cho 4 trang (hero, bento, lookbook, shop, product, checkout)
└── js/
    ├── data.js            # Danh mục, 12 sản phẩm chi tiết, mã giảm giá, lookbook hotspots
    ├── store.js           # Quản lý state cart/wishlist qua localStorage + định dạng tiền
    ├── ui.js              # Header scroll, Cart/Wishlist/Search drawers, toast, mobile menu, product card renderer
    ├── home.js            # Tabs sản phẩm nổi bật, interactive lookbook hotspots, reveal observer
    ├── shop.js            # Đọc URL query, lọc đa tiêu chí, tìm kiếm, sắp xếp, active chips
    ├── product.js         # Render chi tiết theo ?id, chọn biến thể giá động, gallery lightbox, accordion
    └── checkout.js        # Validation form, mã giảm giá, tính phí ship/kiện gỗ, xác nhận đơn hàng
```

---

## 9. Phần để người xây dựng tự quyết định (Left to Builder)

- Quy ước đặt tên class CSS cụ thể (BEM hoặc semantic utility) và chi tiết animation keyframes.
- Nội dung mô tả chi tiết cho 12 sản phẩm, câu chuyện 4 nghệ nhân, và lời nhận xét khách hàng sao cho tự nhiên, sang trọng.
- Cách chọn ảnh phụ trong gallery trang `product.html` (kết hợp ảnh chính + ảnh không gian Lookbook + ảnh chi tiết chế tác hoặc zoom cận cảnh chất liệu).
- Kiểu mã QR minh họa (SVG trang trí) ở mục chuyển khoản ngân hàng trên `checkout.html`.
