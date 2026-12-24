(function () {
  document.addEventListener('DOMContentLoaded', async function () {
    if (window.TrucLam.API) {
      await window.TrucLam.API.loadCatalog();
    }
    const DATA = window.TrucLam.DATA;
    const Store = window.TrucLam.Store;
    const UI = window.TrucLam.UI;

    UI.init('home');

    // 1. Render 5-Category Asymmetric Bento Grid
    const bentoEl = document.getElementById('bento-categories');
    if (bentoEl) {
      bentoEl.innerHTML = DATA.CATEGORIES.map(function (cat) {
        const count = DATA.PRODUCTS.filter(function (p) { return p.category === cat.slug; }).length;
        return (
          '<a href="shop.html?category=' + encodeURIComponent(cat.slug) + '" class="bento-card">' +
            '<img class="bento-card__img" src="' + Store.escapeHTML(cat.image) + '" alt="' + Store.escapeHTML(cat.name) + '" loading="lazy">' +
            '<div class="bento-card__content">' +
              '<div>' +
                '<div class="bento-card__count">' + count + ' tác phẩm</div>' +
                '<h3 class="bento-card__title">' + Store.escapeHTML(cat.name) + '</h3>' +
              '</div>' +
              '<span class="bento-card__arrow" aria-hidden="true">' + UI.ICONS.arrowUpRight + '</span>' +
            '</div>' +
          '</a>'
        );
      }).join('');
    }

    // 2. Render 8 Featured Masterpieces with Quick Category Tabs
    const featuredGrid = document.getElementById('featured-grid');
    const featuredTabs = document.getElementById('featured-tabs');
    const featuredAll = DATA.PRODUCTS.filter(function (p) { return p.isFeatured; });

    function renderFeatured(catSlug) {
      if (!featuredGrid) return;
      const list = catSlug === 'all'
        ? featuredAll
        : DATA.PRODUCTS.filter(function (p) { return p.category === catSlug; });
      featuredGrid.innerHTML = list.map(UI.renderProductCard).join('');
    }

    renderFeatured('all');

    if (featuredTabs) {
      featuredTabs.addEventListener('click', function (e) {
        const btn = e.target.closest('.filter-tab');
        if (!btn) return;
        featuredTabs.querySelectorAll('.filter-tab').forEach(function (t) {
          t.classList.remove('is-active');
          t.setAttribute('aria-selected', 'false');
        });
        btn.classList.add('is-active');
        btn.setAttribute('aria-selected', 'true');
        renderFeatured(btn.getAttribute('data-cat'));
      });
    }

    // 3. Interactive Living Room Lookbook Hotspots
    const hotspotsMount = document.getElementById('lookbook-hotspots');
    const legendMount = document.getElementById('lookbook-legend');
    const popoverEl = document.getElementById('lookbook-popover');
    const stageEl = document.getElementById('lookbook-stage');
    let activeHotspotId = null;

    function selectHotspot(hotspotId) {
      const hs = DATA.LOOKBOOK_HOTSPOTS.find(function (h) { return h.id === hotspotId; });
      if (!hs || !popoverEl) {
        activeHotspotId = null;
        if (popoverEl) popoverEl.classList.add('is-hidden');
        syncHotspotActiveStates();
        return;
      }
      const product = Store.getProductById(hs.productId);
      if (!product) return;

      activeHotspotId = hotspotId;
      syncHotspotActiveStates();

      popoverEl.innerHTML =
        '<button type="button" class="lookbook-popover__close" id="close-lookbook-popover" aria-label="Đóng xem nhanh">' + UI.ICONS.close + '</button>' +
        '<a href="product.html?id=' + encodeURIComponent(product.id) + '">' +
          '<img class="lookbook-popover__img" src="' + Store.escapeHTML(product.image) + '" alt="' + Store.escapeHTML(product.name) + '">' +
        '</a>' +
        '<div class="lookbook-popover__body">' +
          '<div>' +
            '<div style="font-size:var(--text-xs);color:var(--ink-muted);">' + Store.escapeHTML(product.village) + '</div>' +
            '<h3 class="lookbook-popover__title">' + Store.escapeHTML(product.name) + '</h3>' +
            '<div class="price" style="margin-top:0.25rem;color:var(--accent-primary);">' + Store.formatVND(product.price) + '</div>' +
          '</div>' +
          '<div class="lookbook-popover__actions">' +
            '<button type="button" class="btn btn-primary btn-sm js-quick-add" data-product-id="' + Store.escapeHTML(product.id) + '">+ Giỏ hàng</button>' +
            '<a href="product.html?id=' + encodeURIComponent(product.id) + '" class="btn btn-secondary btn-sm">Xem chi tiết</a>' +
          '</div>' +
        '</div>';
      popoverEl.classList.remove('is-hidden');
    }

    function syncHotspotActiveStates() {
      document.querySelectorAll('.hotspot, .lookbook-pill').forEach(function (el) {
        const isCurrent = el.getAttribute('data-hotspot-id') === activeHotspotId;
        el.classList.toggle('is-active', isCurrent);
        el.setAttribute('aria-pressed', isCurrent ? 'true' : 'false');
      });
    }

    if (hotspotsMount && legendMount) {
      hotspotsMount.innerHTML = DATA.LOOKBOOK_HOTSPOTS.map(function (h) {
        return (
          '<button type="button" class="hotspot" data-hotspot-id="' + Store.escapeHTML(h.id) + '" ' +
            'style="left:' + h.xPercent + '%;top:' + h.yPercent + '%;" ' +
            'aria-label="Xem tác phẩm: ' + Store.escapeHTML(h.label) + '" aria-pressed="false">' +
            '<span class="hotspot__dot"></span>' +
          '</button>'
        );
      }).join('');

      legendMount.innerHTML = DATA.LOOKBOOK_HOTSPOTS.map(function (h, idx) {
        return (
          '<button type="button" class="lookbook-pill" data-hotspot-id="' + Store.escapeHTML(h.id) + '" aria-pressed="false">' +
            '0' + (idx + 1) + ' · ' + Store.escapeHTML(h.label) +
          '</button>'
        );
      }).join('');

      // Pre-select the iconic pendant lamp hotspot on load so visitors immediately see the Lookbook interaction
      selectHotspot(DATA.LOOKBOOK_HOTSPOTS[0].id);

      document.addEventListener('click', function (e) {
        const closeBtn = e.target.closest('#close-lookbook-popover');
        if (closeBtn) {
          selectHotspot(null);
          return;
        }
        const trigger = e.target.closest('.hotspot, .lookbook-pill');
        if (trigger) {
          e.stopPropagation();
          selectHotspot(trigger.getAttribute('data-hotspot-id'));
          return;
        }
        if (stageEl && !stageEl.contains(e.target) && !legendMount.contains(e.target)) {
          if (activeHotspotId) selectHotspot(null);
        }
      });
    }

    // 4. Render 3 target customer segments from Table 3.1 (no fabricated quotes or stars)
    const testEl = document.getElementById('testimonials-grid');
    if (testEl) {
      testEl.innerHTML = DATA.TESTIMONIALS.map(function (t) {
        return (
          '<article class="testimonial-card">' +
            '<div>' +
              '<div class="eyebrow" style="margin-bottom:0.65rem;">' + Store.escapeHTML(t.role) + '</div>' +
              '<p class="testimonial-card__quote" style="font-style:normal;font-size:var(--text-base);">' + Store.escapeHTML(t.quote) + '</p>' +
            '</div>' +
            '<div>' +
              '<div class="testimonial-card__author">' + Store.escapeHTML(t.author) + '</div>' +
              '<div class="testimonial-card__role">' + Store.escapeHTML(t.location) + '</div>' +
            '</div>' +
          '</article>'
        );
      }).join('');
    }
  });
})();
