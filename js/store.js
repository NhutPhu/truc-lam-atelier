(function () {
  window.TrucLam = window.TrucLam || {};

  const FREESHIP_THRESHOLD = 2000000;
  const KEYS = {
    cart: 'truc_lam_cart_v1',
    wishlist: 'truc_lam_wishlist_v1',
    lastOrder: 'truc_lam_last_order_v1'
  };

  const memoryFallback = {};
  const listeners = new Set();

  function safeGet(key, fallback) {
    try {
      const raw = window.localStorage.getItem(key);
      if (raw === null) return fallback;
      const parsed = JSON.parse(raw);
      return parsed !== null && parsed !== undefined ? parsed : fallback;
    } catch (_err) {
      return Object.prototype.hasOwnProperty.call(memoryFallback, key)
        ? memoryFallback[key]
        : fallback;
    }
  }

  function safeSet(key, value) {
    memoryFallback[key] = value;
    try {
      window.localStorage.setItem(key, JSON.stringify(value));
    } catch (_err) {
      // Gracefully keep state in memory when localStorage is unavailable or full
    }
  }

  function getData() {
    return window.TrucLam.DATA || {
      CATEGORIES: [],
      FINISHES: [],
      PRODUCTS: [],
      VOUCHERS: {},
      LOOKBOOK_HOTSPOTS: [],
      TESTIMONIALS: []
    };
  }

  function getProductById(productId) {
    return getData().PRODUCTS.find(function (p) { return p.id === productId; }) || null;
  }

  function getCategoryBySlug(slug) {
    return getData().CATEGORIES.find(function (c) { return c.slug === slug; }) || null;
  }

  function getFinishById(finishId) {
    return getData().FINISHES.find(function (f) { return f.id === finishId; }) || null;
  }

  function formatVND(amount) {
    const safeNum = Number.isFinite(Number(amount)) ? Math.max(0, Math.round(Number(amount))) : 0;
    return safeNum.toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.') + '₫';
  }

  function escapeHTML(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function normalizeText(str) {
    return String(str == null ? '' : str)
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/đ/g, 'd')
      .trim();
  }

  function buildKey(productId, sizeLabel, finishId) {
    return productId + '__' + sizeLabel + '__' + finishId;
  }

  function hydrateCart() {
    const raw = safeGet(KEYS.cart, []);
    if (!Array.isArray(raw)) return [];
    return raw
      .filter(function (item) {
        return item && typeof item.productId === 'string' && getProductById(item.productId) && Number(item.qty) > 0;
      })
      .map(function (item) {
        const product = getProductById(item.productId);
        const sizeObj = product.sizes.find(function (s) { return s.label === item.sizeLabel; }) || product.sizes[0];
        const finishId = product.finishes.indexOf(item.finishId) >= 0 ? item.finishId : product.finishes[0];
        const finishObj = getFinishById(finishId);
        const unitPrice = product.price + (sizeObj ? sizeObj.priceDelta : 0);
        return {
          key: buildKey(product.id, sizeObj.label, finishId),
          productId: product.id,
          name: product.name,
          image: product.image,
          sku: product.sku,
          sizeLabel: sizeObj.label,
          finishId: finishId,
          finishName: finishObj ? finishObj.name : '',
          unitPrice: unitPrice,
          qty: Math.max(1, Math.min(99, parseInt(item.qty, 10) || 1))
        };
      });
  }

  function hydrateWishlist() {
    const raw = safeGet(KEYS.wishlist, []);
    if (!Array.isArray(raw)) return [];
    return raw.filter(function (id) {
      return typeof id === 'string' && Boolean(getProductById(id));
    });
  }

  let state = {
    cart: hydrateCart(),
    wishlist: hydrateWishlist()
  };

  function notify() {
    listeners.forEach(function (fn) {
      try {
        fn(state);
      } catch (_e) {
        // Isolate subscriber failures
      }
    });
  }

  function persistCart() {
    const compact = state.cart.map(function (item) {
      return {
        productId: item.productId,
        sizeLabel: item.sizeLabel,
        finishId: item.finishId,
        qty: item.qty
      };
    });
    safeSet(KEYS.cart, compact);
    notify();
  }

  function persistWishlist() {
    safeSet(KEYS.wishlist, state.wishlist);
    notify();
  }

  function getCart() {
    return state.cart.slice();
  }

  function addToCart(options) {
    const opts = options || {};
    const product = getProductById(opts.productId);
    if (!product) return null;

    const sizeObj = product.sizes.find(function (s) { return s.label === opts.sizeLabel; }) || product.sizes[0];
    const finishId = product.finishes.indexOf(opts.finishId) >= 0 ? opts.finishId : product.finishes[0];
    const finishObj = getFinishById(finishId);
    const qtyToAdd = Math.max(1, Math.min(99, parseInt(opts.qty, 10) || 1));
    const key = buildKey(product.id, sizeObj.label, finishId);
    const unitPrice = product.price + (sizeObj ? sizeObj.priceDelta : 0);

    const existing = state.cart.find(function (item) { return item.key === key; });
    if (existing) {
      existing.qty = Math.min(99, existing.qty + qtyToAdd);
    } else {
      state.cart.push({
        key: key,
        productId: product.id,
        name: product.name,
        image: product.image,
        sku: product.sku,
        sizeLabel: sizeObj.label,
        finishId: finishId,
        finishName: finishObj ? finishObj.name : '',
        unitPrice: unitPrice,
        qty: qtyToAdd
      });
    }
    persistCart();
    return key;
  }

  function updateCartQty(key, delta) {
    const idx = state.cart.findIndex(function (item) { return item.key === key; });
    if (idx === -1) return;
    const nextQty = state.cart[idx].qty + Number(delta || 0);
    if (nextQty <= 0) {
      state.cart.splice(idx, 1);
    } else {
      state.cart[idx].qty = Math.min(99, nextQty);
    }
    persistCart();
  }

  function removeFromCart(key) {
    const before = state.cart.length;
    state.cart = state.cart.filter(function (item) { return item.key !== key; });
    if (state.cart.length !== before) {
      persistCart();
    }
  }

  function clearCart() {
    state.cart = [];
    persistCart();
  }

  function getCartCount() {
    return state.cart.reduce(function (sum, item) { return sum + item.qty; }, 0);
  }

  function getCartSubtotal() {
    return state.cart.reduce(function (sum, item) { return sum + item.unitPrice * item.qty; }, 0);
  }

  function getFreeshipProgress() {
    const current = getCartSubtotal();
    const remaining = Math.max(0, FREESHIP_THRESHOLD - current);
    const percent = Math.min(100, Math.round((current / FREESHIP_THRESHOLD) * 100));
    return {
      threshold: FREESHIP_THRESHOLD,
      current: current,
      remaining: remaining,
      percent: percent,
      unlocked: current >= FREESHIP_THRESHOLD
    };
  }

  function getWishlist() {
    return state.wishlist.slice();
  }

  function isWishlisted(productId) {
    return state.wishlist.indexOf(productId) >= 0;
  }

  function toggleWishlist(productId) {
    if (!getProductById(productId)) return false;
    const idx = state.wishlist.indexOf(productId);
    let added = false;
    if (idx >= 0) {
      state.wishlist.splice(idx, 1);
    } else {
      state.wishlist.push(productId);
      added = true;
    }
    persistWishlist();
    return added;
  }

  function saveLastOrder(order) {
    safeSet(KEYS.lastOrder, order);
  }

  function getLastOrder() {
    return safeGet(KEYS.lastOrder, null);
  }

  function subscribe(fn) {
    if (typeof fn !== 'function') return function () {};
    listeners.add(fn);
    return function () {
      listeners.delete(fn);
    };
  }

  function refreshFromData() {
    state.cart = hydrateCart();
    state.wishlist = hydrateWishlist();
    notify();
  }

  window.TrucLam.Store = {
    FREESHIP_THRESHOLD: FREESHIP_THRESHOLD,
    formatVND: formatVND,
    escapeHTML: escapeHTML,
    normalizeText: normalizeText,
    getProductById: getProductById,
    getCategoryBySlug: getCategoryBySlug,
    getFinishById: getFinishById,
    refreshFromData: refreshFromData,
    getCart: getCart,
    addToCart: addToCart,
    updateCartQty: updateCartQty,
    removeFromCart: removeFromCart,
    clearCart: clearCart,
    getCartCount: getCartCount,
    getCartSubtotal: getCartSubtotal,
    getFreeshipProgress: getFreeshipProgress,
    getWishlist: getWishlist,
    isWishlisted: isWishlisted,
    toggleWishlist: toggleWishlist,
    saveLastOrder: saveLastOrder,
    getLastOrder: getLastOrder,
    subscribe: subscribe
  };
})();
