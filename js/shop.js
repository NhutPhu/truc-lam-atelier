(function () {
  document.addEventListener('DOMContentLoaded', async function () {
    if (window.TrucLam.API) {
      await window.TrucLam.API.loadCatalog();
    }
    const DATA = window.TrucLam.DATA;
    const Store = window.TrucLam.Store;
    const UI = window.TrucLam.UI;

    UI.init('shop');

    const PRICE_LABELS = {
      'under-1.5': 'Dưới 1.500.000₫',
      '1.5-3.5': '1.500.000₫ đến 3.500.000₫',
      '3.5-6': '3.500.000₫ đến 6.000.000₫',
      'over-6': 'Trên 6.000.000₫'
    };

    const TAG_MAP = {
      'moi': 'Mới',
      'ban-chay': 'Bán chạy',
      'gioi-han': 'Giới hạn'
    };

    // Safely read initial URL query parameters (Review Focus #2)
    const params = new URLSearchParams(window.location.search);
    const rawCat = params.get('category') || 'all';
    const rawTag = Store.normalizeText(params.get('tag') || '').replace(/\s+/g, '-');
    const validCatSlugs = DATA.CATEGORIES.map(function (c) { return c.slug; });

    const filters = {
      category: validCatSlugs.indexOf(rawCat) >= 0 ? rawCat : 'all',
      price: 'all',
      finish: 'all',
      tag: Object.prototype.hasOwnProperty.call(TAG_MAP, rawTag) ? rawTag : 'all',
      search: (params.get('search') || '').trim(),
      sort: 'featured'
    };

    const catContainer = document.getElementById('filter-categories');
    const priceContainer = document.getElementById('filter-prices');
    const finishContainer = document.getElementById('filter-finishes');
    const searchInput = document.getElementById('shop-search');
    const sortSelect = document.getElementById('shop-sort');
    const gridEl = document.getElementById('shop-grid');
    const chipsEl = document.getElementById('active-chips');
    const countEl = document.getElementById('shop-result-count');
    const titleEl = document.getElementById('shop-banner-title');
    const descEl = document.getElementById('shop-banner-desc');
    const breadcrumbEl = document.getElementById('shop-breadcrumb-current');

    if (searchInput && filters.search) {
      searchInput.value = filters.search;
    }

    function renderSidebarOptions() {
      if (catContainer) {
        const allBtn =
          '<button type="button" class="filter-option' + (filters.category === 'all' ? ' is-active' : '') + '" data-category="all">' +
            '<span>Tất cả sản phẩm</span>' +
            '<span class="filter-option__count">' + DATA.PRODUCTS.length + '</span>' +
          '</button>';
        const catBtns = DATA.CATEGORIES.map(function (c) {
          const count = DATA.PRODUCTS.filter(function (p) { return p.category === c.slug; }).length;
          return (
            '<button type="button" class="filter-option' + (filters.category === c.slug ? ' is-active' : '') + '" data-category="' + Store.escapeHTML(c.slug) + '">' +
              '<span>' + Store.escapeHTML(c.shortName) + '</span>' +
              '<span class="filter-option__count">' + count + '</span>' +
            '</button>'
          );
        }).join('');
        catContainer.innerHTML = allBtn + catBtns;
      }

      if (finishContainer) {
        const allFin =
          '<button type="button" class="finish-option' + (filters.finish === 'all' ? ' is-active' : '') + '" data-finish="all">' +
            '<span class="finish-swatch" style="background:linear-gradient(135deg,#D8B98A 50%,#5A3B24 50%)"></span>' +
            '<span>Tất cả sắc tre</span>' +
          '</button>';
        const finBtns = DATA.FINISHES.map(function (f) {
          return (
            '<button type="button" class="finish-option' + (filters.finish === f.id ? ' is-active' : '') + '" data-finish="' + Store.escapeHTML(f.id) + '">' +
              '<span class="finish-swatch" style="background-color:' + f.hex + '"></span>' +
              '<span>' + Store.escapeHTML(f.name) + '</span>' +
            '</button>'
          );
        }).join('');
        finishContainer.innerHTML = allFin + finBtns;
      }
    }

    function matchesPrice(price, bracket) {
      if (bracket === 'all') return true;
      if (bracket === 'under-1.5') return price < 1500000;
      if (bracket === '1.5-3.5') return price >= 1500000 && price <= 3500000;
      if (bracket === '3.5-6') return price > 3500000 && price <= 6000000;
      if (bracket === 'over-6') return price > 6000000;
      return true;
    }

    function syncURL() {
      try {
        const next = new URLSearchParams();
        if (filters.category !== 'all') next.set('category', filters.category);
        if (filters.tag !== 'all') next.set('tag', filters.tag);
        if (filters.search) next.set('search', filters.search);
        const qs = next.toString();
        const url = window.location.pathname + (qs ? '?' + qs : '');
        window.history.replaceState(null, '', url);
      } catch (_e) {
        // Ignore on restricted file:// origins
      }
    }

    function updateBanner() {
      const cat = Store.getCategoryBySlug(filters.category);
      if (cat) {
        if (titleEl) titleEl.textContent = cat.name;
        if (descEl) descEl.textContent = cat.tagline;
        if (breadcrumbEl) breadcrumbEl.textContent = cat.shortName;
        document.title = cat.name + ' - Nếp Tre';
      } else {
        if (titleEl) titleEl.textContent = filters.search ? 'Kết quả tìm kiếm' : 'Tất cả sản phẩm tre nứa';
        if (descEl) descEl.textContent = 'Sản phẩm nhập trực tiếp từ các làng nghề đối tác, công bố rõ kích thước, dung sai thủ công và hướng dẫn bảo quản chống ẩm mốc trước khi đặt mua.';
        if (breadcrumbEl) breadcrumbEl.textContent = 'Sản phẩm';
        document.title = 'Danh mục sản phẩm - Nếp Tre';
      }
    }

    function renderActiveChips() {
      if (!chipsEl) return;
      const chips = [];

      if (filters.category !== 'all') {
        const cat = Store.getCategoryBySlug(filters.category);
        if (cat) chips.push({ type: 'category', label: 'Danh mục: ' + cat.shortName });
      }
      if (filters.price !== 'all' && PRICE_LABELS[filters.price]) {
        chips.push({ type: 'price', label: 'Giá: ' + PRICE_LABELS[filters.price] });
      }
      if (filters.finish !== 'all') {
        const fin = Store.getFinishById(filters.finish);
        if (fin) chips.push({ type: 'finish', label: 'Hoàn thiện: ' + fin.name });
      }
      if (filters.tag !== 'all' && TAG_MAP[filters.tag]) {
        chips.push({ type: 'tag', label: 'Nhãn: ' + TAG_MAP[filters.tag] });
      }
      if (filters.search) {
        chips.push({ type: 'search', label: 'Từ khóa: "' + filters.search + '"' });
      }

      if (chips.length === 0) {
        chipsEl.innerHTML = '';
        return;
      }

      chipsEl.innerHTML =
        chips.map(function (c) {
          return (
            '<span class="filter-chip">' +
              '<span>' + Store.escapeHTML(c.label) + '</span>' +
              '<button type="button" class="js-remove-chip" data-chip-type="' + c.type + '" aria-label="Bỏ bộ lọc ' + Store.escapeHTML(c.label) + '">✕</button>' +
            '</span>'
          );
        }).join('') +
        '<button type="button" class="btn-ghost" id="clear-all-chips" style="font-size:var(--text-xs);margin-left:0.35rem;">Xóa tất cả bộ lọc</button>';
    }

    function applyFilters() {
      const normSearch = Store.normalizeText(filters.search);
      let list = DATA.PRODUCTS.filter(function (p) {
        if (filters.category !== 'all' && p.category !== filters.category) return false;
        if (!matchesPrice(p.price, filters.price)) return false;
        if (filters.finish !== 'all' && p.finishes.indexOf(filters.finish) === -1) return false;
        if (filters.tag !== 'all' && p.badge !== TAG_MAP[filters.tag]) return false;
        if (normSearch) {
          const hay = Store.normalizeText(p.name + ' ' + p.shortDesc + ' ' + p.material + ' ' + p.village + ' ' + p.artisan);
          if (hay.indexOf(normSearch) === -1) return false;
        }
        return true;
      });

      if (filters.sort === 'price-asc') {
        list.sort(function (a, b) { return a.price - b.price; });
      } else if (filters.sort === 'price-desc') {
        list.sort(function (a, b) { return b.price - a.price; });
      } else if (filters.sort === 'newest') {
        list.sort(function (a, b) {
          const scoreA = a.badge === 'Mới' ? 2 : a.badge === 'Giới hạn' ? 1 : 0;
          const scoreB = b.badge === 'Mới' ? 2 : b.badge === 'Giới hạn' ? 1 : 0;
          return scoreB - scoreA;
        });
      } else {
        list.sort(function (a, b) { return (b.isFeatured ? 1 : 0) - (a.isFeatured ? 1 : 0); });
      }

      // Sync active UI buttons
      if (catContainer) {
        catContainer.querySelectorAll('[data-category]').forEach(function (btn) {
          btn.classList.toggle('is-active', btn.getAttribute('data-category') === filters.category);
        });
      }
      if (priceContainer) {
        priceContainer.querySelectorAll('[data-price]').forEach(function (btn) {
          btn.classList.toggle('is-active', btn.getAttribute('data-price') === filters.price);
        });
      }
      if (finishContainer) {
        finishContainer.querySelectorAll('[data-finish]').forEach(function (btn) {
          btn.classList.toggle('is-active', btn.getAttribute('data-finish') === filters.finish);
        });
      }

      if (countEl) countEl.textContent = list.length + ' sản phẩm';
      updateBanner();
      renderActiveChips();
      syncURL();

      if (!gridEl) return;
      if (list.length === 0) {
        gridEl.innerHTML =
          '<div class="empty-state" style="grid-column:1/-1;">' +
            '<h3 style="font-size:1.75rem;">Không tìm thấy sản phẩm phù hợp</h3>' +
            '<p class="muted" style="max-width:44ch;font-size:var(--text-sm);">Hãy thử điều chỉnh khoảng giá, màu hoàn thiện tre hoặc xóa bộ lọc để xem toàn bộ 13 sản phẩm của Nếp Tre.</p>' +
            '<button type="button" class="btn btn-primary btn-sm" id="empty-reset-btn">Xóa tất cả bộ lọc</button>' +
          '</div>';
        return;
      }

      gridEl.innerHTML = list.map(UI.renderProductCard).join('');
    }

    function resetAllFilters() {
      filters.category = 'all';
      filters.price = 'all';
      filters.finish = 'all';
      filters.tag = 'all';
      filters.search = '';
      filters.sort = 'featured';
      if (searchInput) searchInput.value = '';
      if (sortSelect) sortSelect.value = 'featured';
      applyFilters();
    }

    renderSidebarOptions();
    applyFilters();

    // Event bindings
    if (catContainer) {
      catContainer.addEventListener('click', function (e) {
        const btn = e.target.closest('[data-category]');
        if (!btn) return;
        filters.category = btn.getAttribute('data-category');
        applyFilters();
      });
    }

    if (priceContainer) {
      priceContainer.addEventListener('click', function (e) {
        const btn = e.target.closest('[data-price]');
        if (!btn) return;
        filters.price = btn.getAttribute('data-price');
        applyFilters();
      });
    }

    if (finishContainer) {
      finishContainer.addEventListener('click', function (e) {
        const btn = e.target.closest('[data-finish]');
        if (!btn) return;
        filters.finish = btn.getAttribute('data-finish');
        applyFilters();
      });
    }

    if (searchInput) {
      searchInput.addEventListener('input', function () {
        filters.search = searchInput.value.trim();
        applyFilters();
      });
    }

    if (sortSelect) {
      sortSelect.addEventListener('change', function () {
        filters.sort = sortSelect.value;
        applyFilters();
      });
    }

    const sidebarReset = document.getElementById('sidebar-reset-btn');
    if (sidebarReset) sidebarReset.addEventListener('click', resetAllFilters);

    const openMobileFilter = document.getElementById('open-mobile-filter');
    if (openMobileFilter) {
      openMobileFilter.addEventListener('click', function () {
        const sidebar = document.getElementById('shop-sidebar');
        const backdrop = document.getElementById('overlay-backdrop');
        if (sidebar) sidebar.classList.add('is-open');
        if (backdrop) backdrop.classList.add('is-open');
        document.body.classList.add('no-scroll');
      });
    }

    document.addEventListener('click', function (e) {
      if (e.target.closest('#clear-all-chips') || e.target.closest('#empty-reset-btn')) {
        resetAllFilters();
        return;
      }
      const removeChip = e.target.closest('.js-remove-chip');
      if (removeChip) {
        const type = removeChip.getAttribute('data-chip-type');
        if (type === 'search') {
          filters.search = '';
          if (searchInput) searchInput.value = '';
        } else if (type === 'category' || type === 'price' || type === 'finish' || type === 'tag') {
          filters[type] = 'all';
        }
        applyFilters();
      }
    });
  });
})();
