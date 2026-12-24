(function () {
  document.addEventListener('DOMContentLoaded', async function () {
    if (window.TrucLam.API) {
      await window.TrucLam.API.loadCatalog();
    }
    const DATA = window.TrucLam.DATA;
    const Store = window.TrucLam.Store;
    const UI = window.TrucLam.UI;

    UI.init('shop');

    // Read ?id= safely with fallback to first product (Review Focus #2)
    const params = new URLSearchParams(window.location.search);
    const requestedId = params.get('id');
    const product = Store.getProductById(requestedId) || DATA.PRODUCTS[0];
    if (!product) return;

    const category = Store.getCategoryBySlug(product.category);
    document.title = product.name + ' — TRÚC LÂM Atelier';

    let selectedSizeIdx = 0;
    let selectedFinishId = product.finishes[0];
    let selectedQty = 1;
    let activeImgSrc = product.gallery[0] || product.image;

    // Breadcrumb
    const bcEl = document.getElementById('product-breadcrumb');
    if (bcEl) {
      bcEl.innerHTML =
        '<a href="index.html">Trang chủ</a>' +
        '<span aria-hidden="true">/</span>' +
        '<a href="shop.html">Bộ sưu tập</a>' +
        (category
          ? '<span aria-hidden="true">/</span><a href="shop.html?category=' + encodeURIComponent(category.slug) + '">' + Store.escapeHTML(category.shortName) + '</a>'
          : '') +
        '<span aria-hidden="true">/</span>' +
        '<span>' + Store.escapeHTML(product.name) + '</span>';
    }

    function currentPrice() {
      const sz = product.sizes[selectedSizeIdx] || product.sizes[0];
      return product.price + (sz ? sz.priceDelta : 0);
    }

    function currentDimensions() {
      const sz = product.sizes[selectedSizeIdx] || product.sizes[0];
      return (sz && sz.dimensions) ? sz.dimensions : product.dimensions;
    }

    const rootEl = document.getElementById('product-detail-root');
    if (rootEl) {
      const wishActive = Store.isWishlisted(product.id);
      const initialFinish = Store.getFinishById(selectedFinishId);
      const outOfStock = typeof product.stock === 'number' && product.stock <= 0;

      const thumbsHTML = product.gallery.map(function (src, idx) {
        return (
          '<button type="button" class="gallery-thumb' + (idx === 0 ? ' is-active' : '') + '" data-src="' + Store.escapeHTML(src) + '" aria-label="Xem góc chụp ' + (idx + 1) + '">' +
            '<img src="' + Store.escapeHTML(src) + '" alt="' + Store.escapeHTML(product.name) + ' - ảnh ' + (idx + 1) + '">' +
          '</button>'
        );
      }).join('');

      const finishesHTML = product.finishes.map(function (fId, idx) {
        const fin = Store.getFinishById(fId);
        if (!fin) return '';
        return (
          '<button type="button" class="finish-swatch-btn' + (idx === 0 ? ' is-active' : '') + '" data-finish-id="' + Store.escapeHTML(fin.id) + '" title="' + Store.escapeHTML(fin.name) + '" aria-label="Chọn màu ' + Store.escapeHTML(fin.name) + '">' +
            '<span style="background-color:' + fin.hex + '"></span>' +
          '</button>'
        );
      }).join('');

      const sizesHTML = product.sizes.map(function (sz, idx) {
        const extra = sz.priceDelta > 0 ? ' (+' + Store.formatVND(sz.priceDelta) + ')' : '';
        return (
          '<button type="button" class="size-pill' + (idx === 0 ? ' is-active' : '') + '" data-size-idx="' + idx + '">' +
            Store.escapeHTML(sz.label) + extra +
          '</button>'
        );
      }).join('');

      rootEl.innerHTML =
        '<div class="product-detail__grid">' +
          /* Left Column: Gallery */
          '<div class="product-gallery">' +
            '<div class="product-gallery__main" id="gallery-main-trigger" role="button" tabindex="0" aria-label="Bấm để phóng to ảnh tác phẩm">' +
              '<img id="gallery-main-img" src="' + Store.escapeHTML(activeImgSrc) + '" alt="' + Store.escapeHTML(product.name) + '">' +
              '<span class="product-gallery__zoom-hint">' + UI.ICONS.search + ' Phóng to chi tiết đan</span>' +
            '</div>' +
            '<div class="product-gallery__thumbs" id="gallery-thumbs">' + thumbsHTML + '</div>' +
          '</div>' +

          /* Right Column: Sticky Purchase Info */
          '<div class="product-info">' +
            '<div class="product-info__meta-row">' +
              '<span>' + Store.escapeHTML(category ? category.name : 'Bộ sưu tập') + '</span>' +
              '<span>Mã: ' + Store.escapeHTML(product.sku) + '</span>' +
            '</div>' +

            '<h1 class="product-info__title">' + Store.escapeHTML(product.name) + '</h1>' +

            '<div class="product-info__rating">' +
              '<span class="product-info__stars" aria-label="Đánh giá ' + product.rating + ' trên 5 sao">★★★★★</span>' +
              '<span>' + product.rating.toFixed(1) + ' (' + product.reviewCount + ' đánh giá từ gia chủ & KTS)</span>' +
            '</div>' +

            '<div class="product-info__price price" id="product-live-price">' + Store.formatVND(currentPrice()) + '</div>' +
            '<p class="product-info__desc">' + Store.escapeHTML(product.shortDesc) + '</p>' +

            '<div class="variant-block">' +
              '<div class="variant-block__label">Tông hoàn thiện tre: <strong id="selected-finish-name">' + Store.escapeHTML(initialFinish ? initialFinish.name : '') + '</strong></div>' +
              '<div class="finish-swatches" id="product-finish-swatches">' + finishesHTML + '</div>' +
            '</div>' +

            '<div class="variant-block">' +
              '<div class="variant-block__label">Kích thước chế tác: <strong id="selected-size-dims">' + Store.escapeHTML(currentDimensions()) + '</strong></div>' +
              '<div class="size-pills" id="product-size-pills">' + sizesHTML + '</div>' +
            '</div>' +

            '<div class="purchase-row">' +
              '<div class="qty-stepper" aria-label="Chọn số lượng">' +
                '<button type="button" id="qty-minus" aria-label="Giảm số lượng"' + (outOfStock ? ' disabled' : '') + '>−</button>' +
                '<span id="qty-value">1</span>' +
                '<button type="button" id="qty-plus" aria-label="Tăng số lượng"' + (outOfStock ? ' disabled' : '') + '>+</button>' +
              '</div>' +
              '<button type="button" class="btn btn-primary" id="add-to-cart-btn"' + (outOfStock ? ' disabled' : '') + '>' + (outOfStock ? 'Tạm hết hàng' : 'Thêm vào giỏ hàng') + '</button>' +
              '<button type="button" class="btn btn-secondary js-wishlist-toggle' + (wishActive ? ' is-active' : '') + '" data-product-id="' + Store.escapeHTML(product.id) + '" aria-label="' + (wishActive ? 'Bỏ yêu thích' : 'Lưu vào yêu thích') + '">' + UI.ICONS.heart + '</button>' +
            '</div>' +

            '<button type="button" class="btn btn-accent btn-full" id="buy-now-btn"' + (outOfStock ? ' disabled' : '') + '>' + (outOfStock ? 'Hiện tạm hết hàng trong xưởng' : 'Mua ngay · Thanh toán nhanh') + '</button>' +

            '<div class="artisan-highlight">' +
              '<div>' +
                '<strong>' + Store.escapeHTML(product.artisan) + '</strong>' +
                '<span>' + Store.escapeHTML(product.village) + '</span>' +
              '</div>' +
              '<div style="text-align:right;">' +
                '<strong>' + product.craftHours + ' giờ</strong>' +
                '<span>Chế tác thủ công</span>' +
              '</div>' +
            '</div>' +

            /* 4 Accordions */
            '<div class="accordions" id="product-accordions">' +
              '<div class="accordion-item is-open">' +
                '<button type="button" class="accordion-trigger" aria-expanded="true"><span>Thông số kích thước & Chất liệu</span>' + UI.ICONS.chevronDown + '</button>' +
                '<div class="accordion-panel">' +
                  '<table class="specs-table">' +
                    '<tr><th>Mã tác phẩm</th><td>' + Store.escapeHTML(product.sku) + '</td></tr>' +
                    '<tr><th>Kích thước đang chọn</th><td id="spec-dims-cell">' + Store.escapeHTML(currentDimensions()) + '</td></tr>' +
                    '<tr><th>Trọng lượng</th><td>' + Store.escapeHTML(product.weight) + '</td></tr>' +
                    '<tr><th>Chất liệu</th><td>' + Store.escapeHTML(product.material) + '</td></tr>' +
                    '<tr><th>Thời gian đan tay</th><td>' + product.craftHours + ' giờ chế tác liên tục</td></tr>' +
                  '</table>' +
                '</div>' +
              '</div>' +
              '<div class="accordion-item">' +
                '<button type="button" class="accordion-trigger" aria-expanded="false"><span>Câu chuyện nghệ nhân & Làng nghề</span>' + UI.ICONS.chevronDown + '</button>' +
                '<div class="accordion-panel"><p>' + Store.escapeHTML(product.story) + '</p></div>' +
              '</div>' +
              '<div class="accordion-item">' +
                '<button type="button" class="accordion-trigger" aria-expanded="false"><span>Hướng dẫn bảo quản tre nứa</span>' + UI.ICONS.chevronDown + '</button>' +
                '<div class="accordion-panel"><p>' + Store.escapeHTML(product.care) + '</p></div>' +
              '</div>' +
              '<div class="accordion-item">' +
                '<button type="button" class="accordion-trigger" aria-expanded="false"><span>Đóng gói kiện gỗ & Giao hàng</span>' + UI.ICONS.chevronDown + '</button>' +
                '<div class="accordion-panel"><p>Miễn phí vận chuyển tiêu chuẩn toàn quốc cho đơn hàng từ 2.000.000₫. Với các tác phẩm đèn điêu khắc và tượng kích thước lớn, bạn có thể chọn dịch vụ đóng kiện gỗ bảo vệ chống sốc (+120.000₫) ở bước thanh toán. Đổi mới 1–1 trong 7 ngày nếu phát sinh hư hại vận chuyển.</p></div>' +
              '</div>' +
            '</div>' +
          '</div>' +
        '</div>';
    }

    // Bind Gallery & Lightbox
    const mainImg = document.getElementById('gallery-main-img');
    const mainTrigger = document.getElementById('gallery-main-trigger');
    const thumbsEl = document.getElementById('gallery-thumbs');
    const lightbox = document.getElementById('product-lightbox');
    const lightboxImg = document.getElementById('lightbox-img');
    const closeLightboxBtn = document.getElementById('close-lightbox');
    let lastFocusedTrigger = null;

    if (lightbox) lightbox.inert = true;

    function openLightbox() {
      if (!lightbox || !lightboxImg) return;
      lastFocusedTrigger = document.activeElement;
      lightboxImg.src = activeImgSrc;
      lightboxImg.alt = product.name;
      lightbox.inert = false;
      lightbox.classList.add('is-open');
      document.body.classList.add('no-scroll');
      if (closeLightboxBtn) setTimeout(function () { closeLightboxBtn.focus(); }, 60);
    }

    function closeLightbox() {
      if (!lightbox) return;
      lightbox.classList.remove('is-open');
      lightbox.inert = true;
      document.body.classList.remove('no-scroll');
      if (lastFocusedTrigger && typeof lastFocusedTrigger.focus === 'function') {
        lastFocusedTrigger.focus();
        lastFocusedTrigger = null;
      }
    }

    if (thumbsEl) {
      thumbsEl.addEventListener('click', function (e) {
        const btn = e.target.closest('.gallery-thumb');
        if (!btn) return;
        activeImgSrc = btn.getAttribute('data-src');
        if (mainImg) mainImg.src = activeImgSrc;
        thumbsEl.querySelectorAll('.gallery-thumb').forEach(function (t) {
          t.classList.toggle('is-active', t === btn);
        });
      });
    }

    if (mainTrigger) {
      mainTrigger.addEventListener('click', openLightbox);
      mainTrigger.addEventListener('keydown', function (e) {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          openLightbox();
        }
      });
    }
    if (closeLightboxBtn) closeLightboxBtn.addEventListener('click', closeLightbox);
    if (lightbox) {
      lightbox.addEventListener('click', function (e) {
        if (e.target === lightbox) closeLightbox();
      });
    }

    // Bind Finish Swatches
    const finishWrap = document.getElementById('product-finish-swatches');
    const finishLabel = document.getElementById('selected-finish-name');
    if (finishWrap) {
      finishWrap.addEventListener('click', function (e) {
        const btn = e.target.closest('.finish-swatch-btn');
        if (!btn) return;
        selectedFinishId = btn.getAttribute('data-finish-id');
        const fin = Store.getFinishById(selectedFinishId);
        if (finishLabel && fin) finishLabel.textContent = fin.name;
        finishWrap.querySelectorAll('.finish-swatch-btn').forEach(function (b) {
          b.classList.toggle('is-active', b === btn);
        });
      });
    }

    // Bind Size Pills (Dynamic Price & Dimensions)
    const sizeWrap = document.getElementById('product-size-pills');
    const livePriceEl = document.getElementById('product-live-price');
    const dimsLabel = document.getElementById('selected-size-dims');
    const specDimsCell = document.getElementById('spec-dims-cell');
    if (sizeWrap) {
      sizeWrap.addEventListener('click', function (e) {
        const btn = e.target.closest('.size-pill');
        if (!btn) return;
        selectedSizeIdx = parseInt(btn.getAttribute('data-size-idx'), 10) || 0;
        if (livePriceEl) livePriceEl.textContent = Store.formatVND(currentPrice());
        const dims = currentDimensions();
        if (dimsLabel) dimsLabel.textContent = dims;
        if (specDimsCell) specDimsCell.textContent = dims;
        sizeWrap.querySelectorAll('.size-pill').forEach(function (b) {
          b.classList.toggle('is-active', b === btn);
        });
      });
    }

    // Bind Quantity Stepper
    const qtyMinus = document.getElementById('qty-minus');
    const qtyPlus = document.getElementById('qty-plus');
    const qtyVal = document.getElementById('qty-value');
    function syncQty(next) {
      selectedQty = Math.max(1, Math.min(99, next));
      if (qtyVal) qtyVal.textContent = String(selectedQty);
    }
    if (qtyMinus) qtyMinus.addEventListener('click', function () { syncQty(selectedQty - 1); });
    if (qtyPlus) qtyPlus.addEventListener('click', function () { syncQty(selectedQty + 1); });

    // Bind Add to Cart & Buy Now
    function addSelectedVariant() {
      const sz = product.sizes[selectedSizeIdx] || product.sizes[0];
      Store.addToCart({
        productId: product.id,
        sizeLabel: sz.label,
        finishId: selectedFinishId,
        qty: selectedQty
      });
    }

    const addBtn = document.getElementById('add-to-cart-btn');
    if (addBtn) {
      addBtn.addEventListener('click', function () {
        addSelectedVariant();
        UI.showToast('Đã thêm "' + product.name + '" vào giỏ hàng', 'success');
        UI.openCart();
      });
    }

    const buyNowBtn = document.getElementById('buy-now-btn');
    if (buyNowBtn) {
      buyNowBtn.addEventListener('click', function () {
        addSelectedVariant();
        window.location.href = 'checkout.html';
      });
    }

    // Bind Accordions
    const accEl = document.getElementById('product-accordions');
    if (accEl) {
      accEl.addEventListener('click', function (e) {
        const trigger = e.target.closest('.accordion-trigger');
        if (!trigger) return;
        const item = trigger.closest('.accordion-item');
        const willOpen = !item.classList.contains('is-open');
        item.classList.toggle('is-open', willOpen);
        trigger.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
      });
    }

    // Render 4 Related Products
    const relatedGrid = document.getElementById('related-grid');
    if (relatedGrid) {
      const sameCat = DATA.PRODUCTS.filter(function (p) {
        return p.id !== product.id && p.category === product.category;
      });
      const others = DATA.PRODUCTS.filter(function (p) {
        return p.id !== product.id && p.category !== product.category;
      });
      const related = sameCat.concat(others).slice(0, 4);
      relatedGrid.innerHTML = related.map(UI.renderProductCard).join('');
    }
  });
})();
