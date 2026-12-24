(function () {
  window.TrucLam = window.TrucLam || {};

  const ICONS = {
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"></circle><path d="m20 20-3.5-3.5"></path></svg>',
    heart: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20.4s-7.5-4.8-9.3-9.2C1.2 7.6 3.5 4.2 7 4.2c2 0 3.7 1.1 5 2.8 1.3-1.7 3-2.8 5-2.8 3.5 0 5.8 3.4 4.3 7-1.8 4.4-9.3 9.2-9.3 9.2Z"></path></svg>',
    bag: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 8h12l1 12H5L6 8Z"></path><path d="M9 8V6a3 3 0 0 1 6 0v2"></path></svg>',
    menu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M3 7h18M3 12h18M3 17h18"></path></svg>',
    close: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"></path></svg>',
    arrowUpRight: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17 17 7M9 7h8v8"></path></svg>',
    chevronDown: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"></path></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"></path></svg>',
    user: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="8" r="4"></circle><path d="M4 20c1.6-3.8 5-5.5 8-5.5s6.4 1.7 8 5.5"></path></svg>'
  };

  let initialized = false;
  let lastFocusedTrigger = null;

  function badgeClass(label) {
    if (label === 'Giới hạn') return 'badge badge--limited';
    if (label === 'Mới') return 'badge badge--new';
    if (label === 'Bán chạy') return 'badge badge--bestseller';
    return 'badge';
  }

  function renderProductCard(product) {
    const Store = window.TrucLam.Store;
    const wishActive = Store.isWishlisted(product.id);
    const cat = Store.getCategoryBySlug(product.category);
    const outOfStock = typeof product.stock === 'number' && product.stock <= 0;
    const swatches = product.finishes.map(function (fId) {
      const fin = Store.getFinishById(fId);
      if (!fin) return '';
      return '<span class="swatch-dot" style="background-color:' + fin.hex + '" title="' + Store.escapeHTML(fin.name) + '"></span>';
    }).join('');

    const badges = [];
    if (outOfStock) {
      badges.push('<span class="badge badge--out-of-stock">Tạm hết hàng</span>');
    } else if (product.badge) {
      badges.push('<span class="' + badgeClass(product.badge) + '">' + Store.escapeHTML(product.badge) + '</span>');
    }

    return (
      '<article class="product-card" data-product-id="' + Store.escapeHTML(product.id) + '">' +
        '<div class="product-card__media">' +
          '<a href="product.html?id=' + encodeURIComponent(product.id) + '" aria-label="Xem ' + Store.escapeHTML(product.name) + '">' +
            '<img src="' + Store.escapeHTML(product.image) + '" alt="' + Store.escapeHTML(product.name) + '" loading="lazy">' +
          '</a>' +
          (badges.length
            ? '<div class="product-card__badges">' + badges.join('') + '</div>'
            : '') +
          '<button type="button" class="product-card__wishlist js-wishlist-toggle' + (wishActive ? ' is-active' : '') + '" data-product-id="' + Store.escapeHTML(product.id) + '" aria-label="' + (wishActive ? 'Bỏ yêu thích' : 'Lưu vào yêu thích') + '">' +
            ICONS.heart +
          '</button>' +
          '<div class="product-card__actions">' +
            '<button type="button" class="product-card__quick-add js-quick-add" data-product-id="' + Store.escapeHTML(product.id) + '"' + (outOfStock ? ' disabled' : '') + '>' + (outOfStock ? 'Tạm hết hàng' : '+ Thêm vào giỏ') + '</button>' +
            '<a href="product.html?id=' + encodeURIComponent(product.id) + '" class="product-card__quick-view">Chi tiết</a>' +
          '</div>' +
        '</div>' +
        '<div class="product-card__body">' +
          '<div class="product-card__meta">' +
            '<span>' + Store.escapeHTML(cat ? cat.shortName : '') + '</span>' +
            '<span>' + Store.escapeHTML(product.village.split(',')[0]) + '</span>' +
          '</div>' +
          '<h3 class="product-card__title">' +
            '<a href="product.html?id=' + encodeURIComponent(product.id) + '">' + Store.escapeHTML(product.name) + '</a>' +
          '</h3>' +
          '<div class="product-card__footer">' +
            '<span class="product-card__price price">' + Store.formatVND(product.price) + '</span>' +
            '<div class="product-card__swatches" aria-label="Các tông tre hoàn thiện">' + swatches + '</div>' +
          '</div>' +
        '</div>' +
      '</article>'
    );
  }

  function renderHeader(activeNav) {
    const mount = document.getElementById('site-header');
    if (!mount) return;
    const isHome = activeNav === 'home';
    const loggedIn = window.TrucLam.API && Boolean(window.TrucLam.API.getUserToken());

    mount.innerHTML =
      '<div class="announcement-bar">' +
        'Miễn phí vận chuyển cho đơn từ <span>&nbsp;2.000.000₫&nbsp;</span> · Trích 2% doanh thu cho Quỹ Đồng Hành Nếp Tre' +
      '</div>' +
      '<header class="site-header' + (isHome ? ' site-header--overlay' : '') + '" id="main-header">' +
        '<div class="container header-inner">' +
          '<button type="button" class="btn-icon mobile-menu-btn" id="open-mobile-nav" aria-label="Mở menu điều hướng">' + ICONS.menu + '</button>' +
          '<nav class="nav-desktop" aria-label="Điều hướng chính">' +
            '<a href="index.html" class="nav-link' + (activeNav === 'home' ? ' is-active' : '') + '">Trang chủ</a>' +
            '<a href="shop.html" class="nav-link' + (activeNav === 'shop' ? ' is-active' : '') + '">Sản phẩm</a>' +
            '<a href="policy.html" class="nav-link' + (activeNav === 'policy' ? ' is-active' : '') + '">Chính sách & Quỹ 2%</a>' +
            '<a href="track.html" class="nav-link' + (activeNav === 'track' ? ' is-active' : '') + '">Tra cứu đơn</a>' +
          '</nav>' +
          '<a href="index.html" class="brand-logo" aria-label="Nếp Tre - Trang chủ">' +
            '<span class="brand-logo__main">NẾP TRE</span>' +
            '<span class="brand-logo__sub">GIỮ NẾP VIỆT</span>' +
          '</a>' +
          '<div class="header-actions">' +
            '<button type="button" class="btn-icon" id="open-search" aria-label="Tìm kiếm sản phẩm">' + ICONS.search + '</button>' +
            '<a href="account.html" class="btn-icon" id="header-account-link" aria-label="' + (loggedIn ? 'Tài khoản của tôi (đã đăng nhập)' : 'Đăng nhập / Đăng ký tài khoản') + '" title="' + (loggedIn ? 'Tài khoản của tôi' : 'Đăng nhập / Đăng ký') + '">' +
              ICONS.user +
              (loggedIn ? '<span class="icon-badge" style="min-width:9px;width:9px;height:9px;padding:0;background:#3B5242;" aria-hidden="true"></span>' : '') +
            '</a>' +
            '<button type="button" class="btn-icon" id="open-wishlist" aria-label="Danh sách yêu thích">' +
              ICONS.heart +
              '<span class="icon-badge is-empty" id="wishlist-badge">0</span>' +
            '</button>' +
            '<button type="button" class="btn-icon" id="open-cart" aria-label="Mở giỏ hàng">' +
              ICONS.bag +
              '<span class="icon-badge is-empty" id="cart-badge">0</span>' +
            '</button>' +
          '</div>' +
        '</div>' +
      '</header>';
  }

  function renderFooter() {
    const mount = document.getElementById('site-footer');
    if (!mount) return;
    const cats = window.TrucLam.DATA.CATEGORIES;
    const Store = window.TrucLam.Store;

    mount.innerHTML =
      '<footer class="site-footer">' +
        '<div class="container">' +
          '<div class="footer-grid">' +
            '<div>' +
              '<a href="index.html" class="brand-logo" style="align-items:flex-start;text-align:left;">' +
                '<span class="brand-logo__main">NẾP TRE</span>' +
                '<span class="brand-logo__sub">GIỮ NẾP VIỆT TRONG TỪNG SỢI ĐAN</span>' +
              '</a>' +
              '<p class="footer-brand__desc">Nền tảng bán lẻ trực tuyến sản phẩm thủ công mỹ nghệ và gia dụng tre nứa từ làng nghề Việt Nam, kiểm tra chống ẩm mốc, đóng gói 3 lớp và trích 2% doanh thu cho Quỹ Đồng Hành Nếp Tre.</p>' +
              '<div class="footer-address">' +
                '<span>Chủ thể dự kiến: Hộ kinh doanh Nếp Tre, TP. Hồ Chí Minh</span>' +
                '<span>Đơn vị thực hiện: Nhóm sinh viên Viện CNTT và Điện, Điện tử - ĐH GTVT TP.HCM</span>' +
                '<span>Quyền riêng tư: Dữ liệu cá nhân chỉ dùng xác nhận đơn và giao hàng (Luật BVDLCN 2025)</span>' +
              '</div>' +
            '</div>' +
            '<div>' +
              '<h3 class="footer-col__title">Danh mục sản phẩm</h3>' +
              '<ul class="footer-links">' +
                '<li><a href="shop.html">Tất cả 13 sản phẩm</a></li>' +
                cats.map(function (c) {
                  return '<li><a href="shop.html?category=' + encodeURIComponent(c.slug) + '">' + Store.escapeHTML(c.name) + '</a></li>';
                }).join('') +
              '</ul>' +
            '</div>' +
            '<div>' +
              '<h3 class="footer-col__title">Thông tin và chính sách</h3>' +
              '<ul class="footer-links">' +
                '<li><a href="policy.html#fund-ledger">Sao kê Quỹ Đồng Hành Nếp Tre (2%)</a></li>' +
                '<li><a href="policy.html#return-policy">Chính sách đổi trả 7 ngày & đóng gói 3 lớp</a></li>' +
                '<li><a href="policy.html#privacy-policy">Bảo vệ dữ liệu cá nhân & pháp lý</a></li>' +
                '<li><a href="account.html">Tài khoản và lịch sử đơn hàng</a></li>' +
                '<li><a href="track.html">Tra cứu trạng thái đơn hàng</a></li>' +
                '<li><a href="admin.html">Trang quản trị (Admin)</a></li>' +
                '<li><a href="/docs" target="_blank" rel="noopener">Tài liệu API (Swagger)</a></li>' +
              '</ul>' +
            '</div>' +
            '<div>' +
              '<h3 class="footer-col__title">Nhận tin và ưu đãi</h3>' +
              '<p class="footer-brand__desc" style="margin-top:0;">Nhận thông báo khi có lô hàng làng nghề mới, mã giảm giá khách hàng thân thiết và báo cáo Quỹ Đồng Hành Nếp Tre theo kỳ.</p>' +
              '<form class="footer-newsletter__form" id="newsletter-form" novalidate>' +
                '<label for="newsletter-email" class="sr-only">Email của bạn</label>' +
                '<input type="email" id="newsletter-email" class="footer-newsletter__input" placeholder="Email của bạn..." required>' +
                '<button type="submit" class="btn btn-accent btn-sm">Đăng ký</button>' +
              '</form>' +
              '<div class="footer-newsletter__msg" id="newsletter-msg" role="status" aria-live="polite"></div>' +
            '</div>' +
          '</div>' +
          '<div class="footer-bottom">' +
            '<span>© 2026 Nếp Tre - Giữ nếp Việt trong từng sợi đan.</span>' +
            '<span>Đóng gói 3 lớp hạn chế nhựa · Đổi mới 7 ngày nếu hư hỏng vận chuyển</span>' +
          '</div>' +
        '</div>' +
      '</footer>';
  }

  function renderOverlays() {
    const mount = document.getElementById('site-overlays');
    if (!mount) return;
    const cats = window.TrucLam.DATA.CATEGORIES;
    const Store = window.TrucLam.Store;

    mount.innerHTML =
      '<div class="overlay-backdrop" id="overlay-backdrop"></div>' +

      /* Mobile Navigation Drawer */
      '<aside class="drawer drawer--left" id="mobile-nav-drawer" aria-label="Menu điều hướng di động" aria-hidden="true">' +
        '<div class="drawer__header">' +
          '<span class="drawer__title">NẾP TRE</span>' +
          '<button type="button" class="btn-icon js-close-overlays" aria-label="Đóng menu">' + ICONS.close + '</button>' +
        '</div>' +
        '<div class="drawer__body">' +
          '<nav class="mobile-nav-list">' +
            '<a href="index.html" class="mobile-nav-link">Trang chủ</a>' +
            '<a href="shop.html" class="mobile-nav-link">Tất cả sản phẩm</a>' +
            cats.map(function (c) {
              return '<a href="shop.html?category=' + encodeURIComponent(c.slug) + '" class="mobile-nav-link">' + Store.escapeHTML(c.shortName) + '</a>';
            }).join('') +
            '<a href="policy.html" class="mobile-nav-link">Chính sách & Quỹ Đồng Hành 2%</a>' +
            '<a href="index.html#craft-story" class="mobile-nav-link js-close-overlays">Nguồn cung và đóng gói 3 lớp</a>' +
            '<a href="account.html" class="mobile-nav-link">Tài khoản / Đăng nhập</a>' +
            '<a href="track.html" class="mobile-nav-link">Tra cứu đơn hàng</a>' +
            '<a href="checkout.html" class="mobile-nav-link">Thanh toán</a>' +
            '<a href="admin.html" class="mobile-nav-link">Quản trị viên</a>' +
          '</nav>' +
        '</div>' +
      '</aside>' +

      /* Cart Drawer */
      '<aside class="drawer drawer--right" id="cart-drawer" aria-label="Giỏ hàng" aria-hidden="true">' +
        '<div class="drawer__header">' +
          '<h2 class="drawer__title">Giỏ hàng (<span id="cart-drawer-count">0</span>)</h2>' +
          '<button type="button" class="btn-icon js-close-overlays" aria-label="Đóng giỏ hàng">' + ICONS.close + '</button>' +
        '</div>' +
        '<div class="freeship-bar" id="cart-freeship-bar"></div>' +
        '<div class="drawer__body" id="cart-drawer-body"></div>' +
        '<div class="drawer__footer" id="cart-drawer-footer"></div>' +
      '</aside>' +

      /* Wishlist Drawer */
      '<aside class="drawer drawer--right" id="wishlist-drawer" aria-label="Tác phẩm yêu thích" aria-hidden="true">' +
        '<div class="drawer__header">' +
          '<h2 class="drawer__title">Yêu thích (<span id="wishlist-drawer-count">0</span>)</h2>' +
          '<button type="button" class="btn-icon js-close-overlays" aria-label="Đóng yêu thích">' + ICONS.close + '</button>' +
        '</div>' +
        '<div class="drawer__body" id="wishlist-drawer-body"></div>' +
      '</aside>' +

      /* Live Search Overlay */
      '<div class="search-overlay" id="search-overlay" role="dialog" aria-label="Tìm kiếm tác phẩm" aria-hidden="true">' +
        '<div class="container">' +
          '<form class="search-overlay__bar" id="global-search-form">' +
            ICONS.search +
            '<label for="global-search-input" class="sr-only">Tìm đèn tre, bình hoa, khay trà...</label>' +
            '<input type="search" id="global-search-input" class="search-overlay__input" placeholder="Tìm đèn tre, bình hoa, khay trà, làng nghề..." autocomplete="off">' +
            '<button type="button" class="btn-icon js-close-overlays" aria-label="Đóng tìm kiếm">' + ICONS.close + '</button>' +
          '</form>' +
          '<div class="search-overlay__results" id="global-search-results"></div>' +
        '</div>' +
      '</div>' +

      /* Toast Stack */
      '<div class="toast-stack" id="toast-stack" aria-live="polite" aria-atomic="true"></div>';
  }

  function updateBadgesAndDrawers() {
    const Store = window.TrucLam.Store;
    const cartCount = Store.getCartCount();
    const wishList = Store.getWishlist();

    const cartBadge = document.getElementById('cart-badge');
    const wishBadge = document.getElementById('wishlist-badge');
    if (cartBadge) {
      cartBadge.textContent = String(cartCount);
      cartBadge.classList.toggle('is-empty', cartCount === 0);
    }
    if (wishBadge) {
      wishBadge.textContent = String(wishList.length);
      wishBadge.classList.toggle('is-empty', wishList.length === 0);
    }

    // Sync wishlist heart buttons anywhere on page
    document.querySelectorAll('.js-wishlist-toggle').forEach(function (btn) {
      const pid = btn.getAttribute('data-product-id');
      const active = Store.isWishlisted(pid);
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-label', active ? 'Bỏ yêu thích' : 'Lưu vào yêu thích');
    });

    renderCartContents();
    renderWishlistContents();
  }

  function renderCartContents() {
    const Store = window.TrucLam.Store;
    const countEl = document.getElementById('cart-drawer-count');
    const freeshipEl = document.getElementById('cart-freeship-bar');
    const bodyEl = document.getElementById('cart-drawer-body');
    const footerEl = document.getElementById('cart-drawer-footer');
    if (!bodyEl || !footerEl) return;

    const items = Store.getCart();
    const count = Store.getCartCount();
    const subtotal = Store.getCartSubtotal();
    const fs = Store.getFreeshipProgress();

    if (countEl) countEl.textContent = String(count);

    if (freeshipEl) {
      freeshipEl.innerHTML = fs.unlocked
        ? '<div>Bạn đã mở khóa <strong>Miễn phí vận chuyển toàn quốc</strong> cho đơn hàng này.</div>' +
          '<div class="freeship-bar__track"><div class="freeship-bar__fill" style="width:100%"></div></div>'
        : '<div>Mua thêm <strong>' + Store.formatVND(fs.remaining) + '</strong> để được miễn phí vận chuyển toàn quốc.</div>' +
          '<div class="freeship-bar__track"><div class="freeship-bar__fill" style="width:' + fs.percent + '%"></div></div>';
    }

    if (items.length === 0) {
      bodyEl.innerHTML =
        '<div class="drawer-empty">' +
          ICONS.bag +
          '<p>Giỏ hàng của bạn đang trống.</p>' +
          '<a href="shop.html" class="btn btn-primary btn-sm">Khám phá bộ sưu tập</a>' +
        '</div>';
      footerEl.innerHTML = '';
      footerEl.style.display = 'none';
      return;
    }

    footerEl.style.display = 'flex';
    bodyEl.innerHTML = '<div class="drawer-list">' + items.map(function (item) {
      return (
        '<div class="drawer-item">' +
          '<a href="product.html?id=' + encodeURIComponent(item.productId) + '">' +
            '<img class="drawer-item__img" src="' + Store.escapeHTML(item.image) + '" alt="' + Store.escapeHTML(item.name) + '">' +
          '</a>' +
          '<div class="drawer-item__info">' +
            '<div>' +
              '<div class="drawer-item__top">' +
                '<a href="product.html?id=' + encodeURIComponent(item.productId) + '" class="drawer-item__name">' + Store.escapeHTML(item.name) + '</a>' +
                '<button type="button" class="drawer-item__remove js-cart-remove" data-key="' + Store.escapeHTML(item.key) + '" aria-label="Xóa sản phẩm">Xóa</button>' +
              '</div>' +
              '<div class="drawer-item__variant">' + Store.escapeHTML(item.sizeLabel) + ' · ' + Store.escapeHTML(item.finishName) + '</div>' +
            '</div>' +
            '<div class="drawer-item__bottom">' +
              '<div class="qty-stepper">' +
                '<button type="button" class="js-cart-qty" data-key="' + Store.escapeHTML(item.key) + '" data-delta="-1" aria-label="Giảm số lượng">−</button>' +
                '<span>' + item.qty + '</span>' +
                '<button type="button" class="js-cart-qty" data-key="' + Store.escapeHTML(item.key) + '" data-delta="1" aria-label="Tăng số lượng">+</button>' +
              '</div>' +
              '<span class="price">' + Store.formatVND(item.unitPrice * item.qty) + '</span>' +
            '</div>' +
          '</div>' +
        '</div>'
      );
    }).join('') + '</div>';

    footerEl.innerHTML =
      '<div class="drawer-summary-row">' +
        '<span>Tạm tính</span>' +
        '<strong class="price">' + Store.formatVND(subtotal) + '</strong>' +
      '</div>' +
      '<p class="muted" style="font-size:var(--text-xs);">Phí vận chuyển & mã ưu đãi sẽ được tính ở bước thanh toán.</p>' +
      '<a href="checkout.html" class="btn btn-primary btn-full">Tiến hành thanh toán</a>' +
      '<a href="shop.html" class="btn btn-secondary btn-full">Xem thêm sản phẩm</a>';
  }

  function renderWishlistContents() {
    const Store = window.TrucLam.Store;
    const countEl = document.getElementById('wishlist-drawer-count');
    const bodyEl = document.getElementById('wishlist-drawer-body');
    if (!bodyEl) return;

    const ids = Store.getWishlist();
    if (countEl) countEl.textContent = String(ids.length);

    if (ids.length === 0) {
      bodyEl.innerHTML =
        '<div class="drawer-empty">' +
          ICONS.heart +
          '<p>Chưa có sản phẩm nào được lưu.</p>' +
          '<a href="shop.html" class="btn btn-secondary btn-sm">Xem danh mục sản phẩm</a>' +
        '</div>';
      return;
    }

    bodyEl.innerHTML = '<div class="drawer-list">' + ids.map(function (id) {
      const p = Store.getProductById(id);
      if (!p) return '';
      return (
        '<div class="drawer-item">' +
          '<a href="product.html?id=' + encodeURIComponent(p.id) + '">' +
            '<img class="drawer-item__img" src="' + Store.escapeHTML(p.image) + '" alt="' + Store.escapeHTML(p.name) + '">' +
          '</a>' +
          '<div class="drawer-item__info">' +
            '<div>' +
              '<div class="drawer-item__top">' +
                '<a href="product.html?id=' + encodeURIComponent(p.id) + '" class="drawer-item__name">' + Store.escapeHTML(p.name) + '</a>' +
                '<button type="button" class="drawer-item__remove js-wishlist-toggle" data-product-id="' + Store.escapeHTML(p.id) + '">Bỏ lưu</button>' +
              '</div>' +
              '<div class="drawer-item__variant">' + Store.escapeHTML(p.village) + '</div>' +
            '</div>' +
            '<div class="drawer-item__bottom">' +
              '<span class="price">' + Store.formatVND(p.price) + '</span>' +
              '<button type="button" class="btn btn-primary btn-sm js-quick-add" data-product-id="' + Store.escapeHTML(p.id) + '">Thêm vào giỏ</button>' +
            '</div>' +
          '</div>' +
        '</div>'
      );
    }).join('') + '</div>';
  }

  function renderSearchHits(query) {
    const resultsEl = document.getElementById('global-search-results');
    if (!resultsEl) return;
    const Store = window.TrucLam.Store;
    const norm = Store.normalizeText(query);
    const products = window.TrucLam.DATA.PRODUCTS;

    const matches = norm
      ? products.filter(function (p) {
          const hay = Store.normalizeText(p.name + ' ' + p.shortDesc + ' ' + p.material + ' ' + p.village);
          return hay.indexOf(norm) >= 0;
        })
      : products.slice(0, 4);

    if (matches.length === 0) {
      resultsEl.innerHTML = '<p class="muted" style="grid-column:1/-1;font-size:var(--text-sm);">Không tìm thấy sản phẩm phù hợp với "' + Store.escapeHTML(query) + '".</p>';
      return;
    }

    resultsEl.innerHTML = matches.slice(0, 4).map(function (p) {
      return (
        '<a href="product.html?id=' + encodeURIComponent(p.id) + '" class="search-hit">' +
          '<img src="' + Store.escapeHTML(p.image) + '" alt="' + Store.escapeHTML(p.name) + '">' +
          '<div>' +
            '<div class="search-hit__name">' + Store.escapeHTML(p.name) + '</div>' +
            '<div class="search-hit__price price">' + Store.formatVND(p.price) + '</div>' +
          '</div>' +
        '</a>'
      );
    }).join('');
  }

  function closeAllOverlays(restoreFocus) {
    ['cart-drawer', 'wishlist-drawer', 'mobile-nav-drawer', 'search-overlay'].forEach(function (id) {
      const el = document.getElementById(id);
      if (el) {
        el.classList.remove('is-open');
        el.setAttribute('aria-hidden', 'true');
        el.inert = true;
      }
    });
    const sidebar = document.getElementById('shop-sidebar');
    if (sidebar) sidebar.classList.remove('is-open');

    const lightbox = document.getElementById('product-lightbox');
    if (lightbox) {
      lightbox.classList.remove('is-open');
      lightbox.inert = true;
    }

    const backdrop = document.getElementById('overlay-backdrop');
    if (backdrop) backdrop.classList.remove('is-open');
    document.body.classList.remove('no-scroll');

    if (restoreFocus !== false && lastFocusedTrigger && typeof lastFocusedTrigger.focus === 'function') {
      const target = lastFocusedTrigger;
      lastFocusedTrigger = null;
      target.focus();
    }
  }

  function openOverlay(id) {
    const opener = document.activeElement;
    closeAllOverlays(false);
    lastFocusedTrigger = opener;
    const el = document.getElementById(id);
    const backdrop = document.getElementById('overlay-backdrop');
    if (!el) return;
    el.inert = false;
    el.classList.add('is-open');
    el.setAttribute('aria-hidden', 'false');
    if (backdrop) backdrop.classList.add('is-open');
    document.body.classList.add('no-scroll');

    if (id === 'search-overlay') {
      const input = document.getElementById('global-search-input');
      renderSearchHits(input ? input.value : '');
      if (input) setTimeout(function () { input.focus(); }, 60);
    } else {
      const focusable = el.querySelector('button, a, input, [tabindex]:not([tabindex="-1"])');
      if (focusable) setTimeout(function () { focusable.focus(); }, 60);
    }
  }

  function openCart() {
    openOverlay('cart-drawer');
  }

  function showToast(message, type) {
    const stack = document.getElementById('toast-stack');
    if (!stack) return;
    const toast = document.createElement('div');
    toast.className = 'toast' + (type ? ' toast--' + type : '');
    toast.textContent = message;
    stack.appendChild(toast);
    setTimeout(function () {
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(8px)';
      toast.style.transition = 'opacity 220ms ease, transform 220ms ease';
      setTimeout(function () { toast.remove(); }, 240);
    }, 3000);
  }

  function bindGlobalEvents() {
    if (initialized) return;
    initialized = true;
    const Store = window.TrucLam.Store;

    // Sticky header glass transition + dynamic announcement-bar offset (prevents mobile overlap)
    function syncHeaderPosition() {
      const header = document.getElementById('main-header');
      const ann = document.querySelector('.announcement-bar');
      if (!header) return;
      const annHeight = ann ? ann.offsetHeight : 36;
      const scrolled = window.scrollY > Math.max(24, annHeight);
      header.classList.toggle('is-scrolled', scrolled);
      if (header.classList.contains('site-header--overlay')) {
        header.style.top = scrolled ? '0px' : Math.max(0, annHeight - window.scrollY) + 'px';
      }
    }
    window.addEventListener('scroll', syncHeaderPosition, { passive: true });
    window.addEventListener('resize', syncHeaderPosition, { passive: true });
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(syncHeaderPosition);
    }
    syncHeaderPosition();

    // Delegated clicks
    document.addEventListener('click', function (e) {
      const target = e.target;
      if (!target || !target.closest) return;

      if (target.closest('#open-cart')) { openOverlay('cart-drawer'); return; }
      if (target.closest('#open-wishlist')) { openOverlay('wishlist-drawer'); return; }
      if (target.closest('#open-search')) { openOverlay('search-overlay'); return; }
      if (target.closest('#open-mobile-nav')) { openOverlay('mobile-nav-drawer'); return; }
      if (target.closest('#overlay-backdrop') || target.closest('.js-close-overlays')) {
        closeAllOverlays();
        return;
      }

      const quickAdd = target.closest('.js-quick-add');
      if (quickAdd) {
        if (quickAdd.disabled) return;
        const pid = quickAdd.getAttribute('data-product-id');
        const p = Store.getProductById(pid);
        if (p) {
          if (typeof p.stock === 'number' && p.stock <= 0) {
            showToast('"' + p.name + '" hiện đang tạm hết hàng', 'error');
            return;
          }
          Store.addToCart({ productId: pid, qty: 1 });
          showToast('Đã thêm "' + p.name + '" vào giỏ hàng', 'success');
          openCart();
        }
        return;
      }

      const wishBtn = target.closest('.js-wishlist-toggle');
      if (wishBtn) {
        const pid = wishBtn.getAttribute('data-product-id');
        const p = Store.getProductById(pid);
        if (p) {
          const added = Store.toggleWishlist(pid);
          showToast(added ? 'Đã lưu "' + p.name + '" vào yêu thích' : 'Đã bỏ lưu "' + p.name + '"', 'info');
        }
        return;
      }

      const qtyBtn = target.closest('.js-cart-qty');
      if (qtyBtn) {
        Store.updateCartQty(qtyBtn.getAttribute('data-key'), parseInt(qtyBtn.getAttribute('data-delta'), 10));
        return;
      }

      const removeBtn = target.closest('.js-cart-remove');
      if (removeBtn) {
        Store.removeFromCart(removeBtn.getAttribute('data-key'));
        showToast('Đã xóa sản phẩm khỏi giỏ hàng', 'info');
        return;
      }
    });

    // Global Search live input & submit
    document.addEventListener('input', function (e) {
      if (e.target && e.target.id === 'global-search-input') {
        renderSearchHits(e.target.value);
      }
    });

    document.addEventListener('submit', function (e) {
      if (e.target && e.target.id === 'global-search-form') {
        e.preventDefault();
        const input = document.getElementById('global-search-input');
        const q = input ? input.value.trim() : '';
        window.location.href = q ? 'shop.html?search=' + encodeURIComponent(q) : 'shop.html';
        return;
      }

      if (e.target && e.target.id === 'newsletter-form') {
        e.preventDefault();
        const emailInput = document.getElementById('newsletter-email');
        const msgEl = document.getElementById('newsletter-msg');
        const val = emailInput ? emailInput.value.trim() : '';
        const emailOk = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val);
        if (!emailOk) {
          if (msgEl) {
            msgEl.style.color = '#E89B8B';
            msgEl.textContent = 'Vui lòng nhập địa chỉ email hợp lệ.';
          }
          return;
        }
        if (msgEl) {
          msgEl.style.color = '#9BD0A8';
          msgEl.textContent = 'Đã ghi nhận email ' + val + ' để gửi thông báo lô hàng mới và báo cáo Quỹ Đồng Hành Nếp Tre.';
        }
        if (emailInput) emailInput.value = '';
        showToast('Đăng ký nhận thông báo thành công.', 'success');
      }
    });

    // Escape closes all drawers/modals
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        closeAllOverlays();
      }
    });

    Store.subscribe(updateBadgesAndDrawers);
  }

  function initRevealObserver() {
    const els = document.querySelectorAll('.reveal');
    if (!els.length) return;
    if (!('IntersectionObserver' in window)) {
      els.forEach(function (el) { el.classList.add('is-visible'); });
      return;
    }
    const observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add('is-visible');
          observer.unobserve(entry.target);
        }
      });
    }, { threshold: 0.12 });
    els.forEach(function (el) { observer.observe(el); });
  }

  function init(activeNav) {
    renderHeader(activeNav);
    renderFooter();
    renderOverlays();
    ['cart-drawer', 'wishlist-drawer', 'mobile-nav-drawer', 'search-overlay'].forEach(function (id) {
      const el = document.getElementById(id);
      if (el) el.inert = true;
    });
    bindGlobalEvents();
    updateBadgesAndDrawers();
    initRevealObserver();
    if (window.TrucLam.Chatbot && activeNav !== 'admin') {
      window.TrucLam.Chatbot.init();
    }
  }

  window.TrucLam.UI = {
    ICONS: ICONS,
    init: init,
    renderProductCard: renderProductCard,
    openCart: openCart,
    openOverlay: openOverlay,
    closeAllOverlays: closeAllOverlays,
    showToast: showToast,
    initRevealObserver: initRevealObserver
  };
})();
