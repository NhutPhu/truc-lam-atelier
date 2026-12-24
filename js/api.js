(function () {
  window.TrucLam = window.TrucLam || {};

  function isHTTP() {
    return window.location.protocol === 'http:' || window.location.protocol === 'https:';
  }

  let catalogPromise = null;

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
      catalogPromise = requestJSON('/api/catalog')
        .then(function (remote) {
          if (remote && Array.isArray(remote.PRODUCTS) && remote.PRODUCTS.length > 0) {
            window.TrucLam.DATA = remote;
            if (window.TrucLam.Store && typeof window.TrucLam.Store.refreshFromData === 'function') {
              window.TrucLam.Store.refreshFromData();
            }
          }
          return window.TrucLam.DATA;
        })
        .catch(function () {
          // Graceful fallback to static js/data.js if backend is unreachable
          return window.TrucLam.DATA;
        });
    }
    return catalogPromise;
  }

  function validateVoucher(payload) {
    if (!isHTTP()) return Promise.reject(new Error('offline'));
    return requestJSON('/api/vouchers/validate', { method: 'POST', body: payload });
  }

  function createOrder(payload) {
    if (!isHTTP()) return Promise.reject(new Error('offline'));
    return requestJSON('/api/orders', { method: 'POST', body: payload });
  }

  function trackOrder(code) {
    if (!isHTTP()) return Promise.reject(new Error('Vui lòng chạy qua máy chủ FastAPI để tra cứu đơn hàng.'));
    return requestJSON('/api/orders/track?code=' + encodeURIComponent(code));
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
    loadCatalog: loadCatalog,
    validateVoucher: validateVoucher,
    createOrder: createOrder,
    trackOrder: trackOrder,
    sendChat: sendChat,
    adminRequest: adminRequest
  };
})();
