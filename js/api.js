(function () {
  window.TrucLam = window.TrucLam || {};

  const USER_TOKEN_KEY = 'truc_lam_user_token_v1';
  const USER_PROFILE_KEY = 'truc_lam_user_profile_v1';

  function isHTTP() {
    return window.location.protocol === 'http:' || window.location.protocol === 'https:';
  }

  function getUserToken() {
    try {
      return window.localStorage.getItem(USER_TOKEN_KEY) || '';
    } catch (_e) {
      return '';
    }
  }

  function setUserSession(token, user) {
    try {
      if (token) {
        window.localStorage.setItem(USER_TOKEN_KEY, token);
        if (user) window.localStorage.setItem(USER_PROFILE_KEY, JSON.stringify(user));
      } else {
        window.localStorage.removeItem(USER_TOKEN_KEY);
        window.localStorage.removeItem(USER_PROFILE_KEY);
      }
    } catch (_e) {}
  }

  function getCachedUser() {
    try {
      const raw = window.localStorage.getItem(USER_PROFILE_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch (_e) {
      return null;
    }
  }

  const CATALOG_CACHE_KEY = 'truc_lam_catalog_cache_v1';
  const CATALOG_CACHE_TTL_MS = 45000;
  let catalogPromise = null;

  function applyCatalogData(remote) {
    if (remote && Array.isArray(remote.PRODUCTS) && remote.PRODUCTS.length > 0) {
      window.TrucLam.DATA = remote;
      if (window.TrucLam.Store && typeof window.TrucLam.Store.refreshFromData === 'function') {
        window.TrucLam.Store.refreshFromData();
      }
      return true;
    }
    return false;
  }

  function readSessionCatalog() {
    try {
      const raw = window.sessionStorage.getItem(CATALOG_CACHE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      if (parsed && parsed.ts && (Date.now() - parsed.ts) < CATALOG_CACHE_TTL_MS && parsed.data) {
        return parsed.data;
      }
    } catch (_e) {}
    return null;
  }

  function writeSessionCatalog(data) {
    try {
      window.sessionStorage.setItem(CATALOG_CACHE_KEY, JSON.stringify({ ts: Date.now(), data: data }));
    } catch (_e) {}
  }

  async function requestJSON(path, options) {
    const opts = Object.assign({ headers: {} }, options || {});
    if (opts.body && typeof opts.body !== 'string') {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(opts.body);
    }
    const res = await fetch(path, opts);
    let data = null;
    try {
      data = await res.json();
    } catch (_e) {
      data = null;
    }
    if (!res.ok) {
      const msg = (data && (data.detail || data.message)) || ('Lỗi kết nối máy chủ (' + res.status + ')');
      const err = new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
      err.status = res.status;
      err.data = data;
      throw err;
    }
    return data;
  }

  function loadCatalog() {
    if (!isHTTP()) {
      return Promise.resolve(window.TrucLam.DATA);
    }
    if (!catalogPromise) {
      const cached = readSessionCatalog();
      if (cached && applyCatalogData(cached)) {
        catalogPromise = Promise.resolve(window.TrucLam.DATA);
        return catalogPromise;
      }
      catalogPromise = requestJSON('/api/catalog')
        .then(function (remote) {
          if (applyCatalogData(remote)) {
            writeSessionCatalog(remote);
          }
          return window.TrucLam.DATA;
        })
        .catch(function () {
          return window.TrucLam.DATA;
        });
    }
    return catalogPromise;
  }

  function validateVoucher(payload) {
    if (!isHTTP()) return Promise.reject(new Error('offline'));
    return requestJSON('/api/vouchers/validate', { method: 'POST', body: payload });
  }

  function createOrder(payload, idempotencyKey) {
    if (!isHTTP()) return Promise.reject(new Error('offline'));
    const headers = {};
    const tok = getUserToken();
    if (tok) headers['Authorization'] = 'Bearer ' + tok;
    if (idempotencyKey) headers['X-Idempotency-Key'] = idempotencyKey;
    return requestJSON('/api/orders', { method: 'POST', headers: headers, body: payload }).then(function (res) {
      try { window.sessionStorage.removeItem(CATALOG_CACHE_KEY); } catch (_e) {}
      return res;
    });
  }

  function trackOrder(code) {
    if (!isHTTP()) return Promise.reject(new Error('Vui lòng chạy qua máy chủ FastAPI để tra cứu đơn hàng.'));
    return requestJSON('/api/orders/track?code=' + encodeURIComponent(code));
  }

  function cancelOrder(code, payload) {
    if (!isHTTP()) return Promise.reject(new Error('Vui lòng chạy qua máy chủ FastAPI để hủy đơn hàng.'));
    const headers = {};
    const tok = getUserToken();
    if (tok) headers['Authorization'] = 'Bearer ' + tok;
    return requestJSON('/api/orders/' + encodeURIComponent(code) + '/cancel', {
      method: 'POST',
      headers: headers,
      body: payload
    }).then(function (res) {
      try { window.sessionStorage.removeItem(CATALOG_CACHE_KEY); } catch (_e) {}
      return res;
    });
  }

  function confirmTransfer(code, payload) {
    if (!isHTTP()) return Promise.reject(new Error('Vui lòng chạy qua máy chủ FastAPI để báo đã chuyển khoản.'));
    const headers = {};
    const tok = getUserToken();
    if (tok) headers['Authorization'] = 'Bearer ' + tok;
    return requestJSON('/api/orders/' + encodeURIComponent(code) + '/confirm-transfer', {
      method: 'POST',
      headers: headers,
      body: payload || {}
    });
  }

  function requestRefund(code, payload) {
    if (!isHTTP()) return Promise.reject(new Error('Vui lòng chạy qua máy chủ FastAPI để gửi yêu cầu hoàn tiền.'));
    const headers = {};
    const tok = getUserToken();
    if (tok) headers['Authorization'] = 'Bearer ' + tok;
    return requestJSON('/api/orders/' + encodeURIComponent(code) + '/refund-request', {
      method: 'POST',
      headers: headers,
      body: payload
    });
  }

  function getFundSummary() {
    if (!isHTTP()) return Promise.reject(new Error('offline'));
    return requestJSON('/api/fund-summary');
  }

  function getPaymentConfig() {
    if (!isHTTP()) return Promise.resolve({ vnpay_configured: false, vnpay_mode: 'offline', email_configured: false });
    return requestJSON('/api/payments/config');
  }

  function retryVnpay(orderCode) {
    const headers = {};
    const tok = getUserToken();
    if (tok) headers['Authorization'] = 'Bearer ' + tok;
    return requestJSON('/api/payments/vnpay/retry/' + encodeURIComponent(orderCode), { method: 'POST', headers: headers });
  }

  function completeSimulator(payload) {
    return requestJSON('/api/payments/simulator/complete', { method: 'POST', body: payload });
  }

  function registerUser(payload) {
    return requestJSON('/api/auth/register', { method: 'POST', body: payload });
  }

  function loginUser(payload) {
    return requestJSON('/api/auth/login', { method: 'POST', body: payload });
  }

  function getMe() {
    const tok = getUserToken();
    return requestJSON('/api/auth/me', { headers: { Authorization: 'Bearer ' + tok } });
  }

  function updateMe(payload) {
    const tok = getUserToken();
    return requestJSON('/api/auth/me', { method: 'PATCH', headers: { Authorization: 'Bearer ' + tok }, body: payload });
  }

  function getMyOrders() {
    const tok = getUserToken();
    return requestJSON('/api/auth/my-orders', { headers: { Authorization: 'Bearer ' + tok } });
  }

  function sendChat(payload) {
    if (!isHTTP()) {
      return Promise.resolve({
        reply: 'Chatbot RAG cần chạy qua máy chủ FastAPI (http://127.0.0.1:8000 hoặc link Render) để truy vấn dữ liệu sản phẩm và Local AI.',
        products: [],
        sources: [],
        provider_used: 'offline',
        retrieval_mode: 'offline'
      });
    }
    return requestJSON('/api/chat', { method: 'POST', body: payload });
  }

  function adminRequest(path, options, token) {
    const opts = Object.assign({ headers: {} }, options || {});
    if (token) {
      opts.headers['Authorization'] = 'Bearer ' + token;
    }
    return requestJSON(path, opts);
  }

  window.TrucLam.API = {
    isHTTP: isHTTP,
    getUserToken: getUserToken,
    setUserSession: setUserSession,
    getCachedUser: getCachedUser,
    loadCatalog: loadCatalog,
    validateVoucher: validateVoucher,
    createOrder: createOrder,
    trackOrder: trackOrder,
    cancelOrder: cancelOrder,
    confirmTransfer: confirmTransfer,
    requestRefund: requestRefund,
    getFundSummary: getFundSummary,
    getPaymentConfig: getPaymentConfig,
    retryVnpay: retryVnpay,
    completeSimulator: completeSimulator,
    registerUser: registerUser,
    loginUser: loginUser,
    getMe: getMe,
    updateMe: updateMe,
    getMyOrders: getMyOrders,
    sendChat: sendChat,
    adminRequest: adminRequest
  };
})();
