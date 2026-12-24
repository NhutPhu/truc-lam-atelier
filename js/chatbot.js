(function () {
  window.TrucLam = window.TrucLam || {};

  const QUICK_PROMPTS = [
    'Tư vấn đèn tre cho phòng 25m2',
    'Quà tặng xanh dưới 2 triệu',
    'Cách bảo quản tre chống ẩm mốc',
    'Quỹ Đồng Hành Nếp Tre 2% là gì?'
  ];

  const PROVIDER_LABELS = {
    ollama: 'Local AI · Ollama',
    groq: 'Cloud AI · Groq',
    rag_only: 'RAG nội bộ',
    offline: 'Chế độ Offline'
  };

  let mounted = false;
  let isSending = false;
  let history = [];
  let sessionId = '';

  function getSessionId() {
    if (sessionId) return sessionId;
    try {
      const existing = window.sessionStorage.getItem('truc_lam_chat_sid');
      if (existing) {
        sessionId = existing;
        return sessionId;
      }
      sessionId = 'tl-' + Math.random().toString(36).slice(2, 10);
      window.sessionStorage.setItem('truc_lam_chat_sid', sessionId);
    } catch (_e) {
      sessionId = 'tl-session';
    }
    return sessionId;
  }

  function renderProductMiniCard(p) {
    const Store = window.TrucLam.Store;
    const outOfStock = typeof p.stock === 'number' && p.stock <= 0;
    return (
      '<div class="chat-prod-card">' +
        '<a href="product.html?id=' + encodeURIComponent(p.id) + '">' +
          '<img src="' + Store.escapeHTML(p.image) + '" alt="' + Store.escapeHTML(p.name) + '">' +
        '</a>' +
        '<div>' +
          '<div class="chat-prod-card__title">' +
            '<a href="product.html?id=' + encodeURIComponent(p.id) + '">' + Store.escapeHTML(p.name) + '</a>' +
          '</div>' +
          '<div class="chat-prod-card__price price">' + Store.formatVND(p.price) + (outOfStock ? ' · Tạm hết hàng' : '') + '</div>' +
          '<div class="chat-prod-card__actions">' +
            '<button type="button" class="btn btn-primary js-quick-add" data-product-id="' + Store.escapeHTML(p.id) + '"' + (outOfStock ? ' disabled' : '') + '>' + (outOfStock ? 'Hết hàng' : '+ Giỏ hàng') + '</button>' +
            '<a href="product.html?id=' + encodeURIComponent(p.id) + '" class="btn btn-secondary">Xem</a>' +
          '</div>' +
        '</div>' +
      '</div>'
    );
  }

  function appendMessage(role, text, meta) {
    const list = document.getElementById('chatbot-messages');
    if (!list) return;
    const Store = window.TrucLam.Store;

    const wrap = document.createElement('div');
    wrap.className = 'chat-msg chat-msg--' + (role === 'user' ? 'user' : 'bot');

    const bubble = document.createElement('div');
    bubble.className = 'chat-bubble';
    bubble.textContent = text;
    wrap.appendChild(bubble);

    if (role !== 'user' && meta) {
      if (Array.isArray(meta.products) && meta.products.length > 0) {
        const prodWrap = document.createElement('div');
        prodWrap.className = 'chat-products';
        prodWrap.innerHTML = meta.products.map(renderProductMiniCard).join('');
        wrap.appendChild(prodWrap);
      }

      if (meta.provider_used) {
        const ragMeta = document.createElement('div');
        ragMeta.className = 'chat-rag-meta';
        const provLabel = PROVIDER_LABELS[meta.provider_used] || meta.provider_used;
        const modeLabel = meta.retrieval_mode === 'hybrid_vector' ? 'Vector + BM25 RAG' : 'Hybrid RAG';
        const srcCount = Array.isArray(meta.sources) ? meta.sources.length : 0;
        ragMeta.innerHTML =
          '<span class="chat-rag-pill">' + Store.escapeHTML(modeLabel) + '</span>' +
          '<span>' + Store.escapeHTML(provLabel) + (srcCount ? ' · ' + srcCount + ' nguồn' : '') + '</span>';
        wrap.appendChild(ragMeta);
      }
    }

    list.appendChild(wrap);
    list.scrollTop = list.scrollHeight;
  }

  function showTyping() {
    const list = document.getElementById('chatbot-messages');
    if (!list) return;
    const row = document.createElement('div');
    row.className = 'chat-msg chat-msg--bot';
    row.id = 'chatbot-typing-row';
    row.innerHTML = '<div class="chat-typing" aria-label="Trợ lý đang tư vấn"><span></span><span></span><span></span></div>';
    list.appendChild(row);
    list.scrollTop = list.scrollHeight;
  }

  function hideTyping() {
    const row = document.getElementById('chatbot-typing-row');
    if (row) row.remove();
  }

  async function submitUserMessage(text) {
    const msg = String(text || '').trim();
    if (!msg || isSending) return;
    const input = document.getElementById('chatbot-input');
    const sendBtn = document.getElementById('chatbot-send-btn');

    isSending = true;
    if (input) input.value = '';
    if (sendBtn) sendBtn.disabled = true;

    appendMessage('user', msg);
    showTyping();

    try {
      const res = await window.TrucLam.API.sendChat({
        message: msg,
        history: history.slice(-6),
        session_id: getSessionId()
      });
      hideTyping();
      appendMessage('bot', res.reply || 'Cảm ơn bạn đã liên hệ Nếp Tre.', res);
      history.push({ role: 'user', content: msg });
      history.push({ role: 'assistant', content: res.reply || '' });
      if (history.length > 12) history = history.slice(-12);
    } catch (err) {
      hideTyping();
      appendMessage('bot', (err && err.message) || 'Xin lỗi, trợ lý đang bận. Bạn thử lại sau vài giây nhé!');
    } finally {
      isSending = false;
      if (sendBtn) sendBtn.disabled = false;
      if (input) input.focus();
    }
  }

  function togglePanel(forceOpen) {
    const panel = document.getElementById('chatbot-panel');
    const launcher = document.getElementById('chatbot-launcher');
    if (!panel) return;
    const willOpen = typeof forceOpen === 'boolean' ? forceOpen : !panel.classList.contains('is-open');
    panel.classList.toggle('is-open', willOpen);
    panel.setAttribute('aria-hidden', willOpen ? 'false' : 'true');
    panel.inert = !willOpen;
    if (launcher) launcher.setAttribute('aria-expanded', willOpen ? 'true' : 'false');
    if (willOpen) {
      const input = document.getElementById('chatbot-input');
      if (input) setTimeout(function () { input.focus(); }, 80);
    }
  }

  function init() {
    if (mounted) return;
    mounted = true;

    const Store = window.TrucLam.Store;
    const host = document.createElement('div');
    host.id = 'truc-lam-chatbot-root';
    host.innerHTML =
      '<button type="button" class="chatbot-launcher" id="chatbot-launcher" aria-expanded="false" aria-controls="chatbot-panel">' +
        '<span class="chatbot-launcher__dot" aria-hidden="true"></span>' +
        '<span>Tư vấn sản phẩm</span>' +
      '</button>' +
      '<section class="chatbot-panel" id="chatbot-panel" role="dialog" aria-label="Trợ lý tra cứu sản phẩm Nếp Tre" aria-hidden="true">' +
        '<div class="chatbot-header">' +
          '<div>' +
            '<div class="chatbot-header__title">Trợ lý Nếp Tre</div>' +
            '<div class="chatbot-header__sub">Tra cứu sản phẩm, đóng gói và Quỹ 2%</div>' +
          '</div>' +
          '<button type="button" class="btn-icon" id="chatbot-close-btn" aria-label="Đóng khung chat">✕</button>' +
        '</div>' +
        '<div class="chatbot-messages" id="chatbot-messages" aria-live="polite"></div>' +
        '<div class="chatbot-quick-prompts" id="chatbot-quick-prompts">' +
          QUICK_PROMPTS.map(function (q) {
            return '<button type="button" class="chat-chip" data-prompt="' + Store.escapeHTML(q) + '">' + Store.escapeHTML(q) + '</button>';
          }).join('') +
        '</div>' +
        '<form class="chatbot-form" id="chatbot-form">' +
          '<label for="chatbot-input" class="sr-only">Nhập câu hỏi tư vấn decor hoặc ngân sách</label>' +
          '<input type="text" id="chatbot-input" class="input" maxlength="500" placeholder="Hỏi kích thước đèn, quà dưới 2 triệu, cách bảo quản..." autocomplete="off">' +
          '<button type="submit" class="btn btn-accent btn-sm" id="chatbot-send-btn">Gửi</button>' +
        '</form>' +
      '</section>';

    document.body.appendChild(host);
    const panel = document.getElementById('chatbot-panel');
    if (panel) panel.inert = true;

    appendMessage(
      'bot',
      'Xin chào bạn. Trợ lý Nếp Tre hỗ trợ tra cứu sản phẩm tre nứa theo ngân sách và diện tích phòng, hướng dẫn bảo quản chống ẩm mốc, quy trình đóng gói 3 lớp và thông tin Quỹ Đồng Hành Nếp Tre (trích 2% doanh thu). Bạn đang tìm loại sản phẩm nào?'
    );

    const launcher = document.getElementById('chatbot-launcher');
    const closeBtn = document.getElementById('chatbot-close-btn');
    const form = document.getElementById('chatbot-form');
    const chips = document.getElementById('chatbot-quick-prompts');

    if (launcher) launcher.addEventListener('click', function () { togglePanel(); });
    if (closeBtn) closeBtn.addEventListener('click', function () { togglePanel(false); });
    if (form) {
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        const input = document.getElementById('chatbot-input');
        submitUserMessage(input ? input.value : '');
      });
    }
    if (chips) {
      chips.addEventListener('click', function (e) {
        const btn = e.target.closest('.chat-chip');
        if (!btn) return;
        submitUserMessage(btn.getAttribute('data-prompt'));
      });
    }
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && panel && panel.classList.contains('is-open')) {
        togglePanel(false);
        if (launcher) launcher.focus();
      }
    });
  }

  window.TrucLam.Chatbot = {
    init: init,
    togglePanel: togglePanel
  };
})();
