(function () {
  document.addEventListener('DOMContentLoaded', function () {
    const Store = window.TrucLam.Store;
    const API = window.TrucLam.API;
    const TOKEN_KEY = 'truc_lam_admin_token';

    let token = '';
    try {
      token = window.sessionStorage.getItem(TOKEN_KEY) || '';
    } catch (_e) {
      token = '';
    }

    let cachedProducts = [];
    let cachedOrders = [];

    const loginSection = document.getElementById('admin-login-section');
    const dashboardSection = document.getElementById('admin-dashboard');
    const logoutBtn = document.getElementById('admin-logout-btn');
    const revokeDeviceBtn = document.getElementById('admin-revoke-device-btn');
    const loginForm = document.getElementById('admin-login-form');
    const loginErr = document.getElementById('admin-login-error');

    function showToast(message, type) {
      const stack = document.getElementById('toast-stack');
      if (!stack) return;
      const t = document.createElement('div');
      t.className = 'toast' + (type ? ' toast--' + type : '');
      t.textContent = message;
      stack.appendChild(t);
      setTimeout(function () { t.remove(); }, 3000);
    }

    function setToken(nextToken) {
      token = nextToken || '';
      try {
        if (token) window.sessionStorage.setItem(TOKEN_KEY, token);
        else window.sessionStorage.removeItem(TOKEN_KEY);
      } catch (_e) {}
    }

    function showView(authenticated) {
      if (loginSection) loginSection.style.display = authenticated ? 'none' : 'block';
      if (dashboardSection) dashboardSection.style.display = authenticated ? 'block' : 'none';
      if (logoutBtn) logoutBtn.style.display = authenticated ? 'inline-flex' : 'none';
      if (revokeDeviceBtn) revokeDeviceBtn.style.display = authenticated ? 'inline-flex' : 'none';
    }

    async function loadStats() {
      const stats = await API.adminRequest('/api/admin/stats', {}, token);
      const grid = document.getElementById('admin-stats-grid');
      if (!grid) return;
      grid.innerHTML =
        '<div class="stat-card"><div class="stat-card__label">Tổng đơn hàng</div><div class="stat-card__value price">' + stats.total_orders + '</div></div>' +
        '<div class="stat-card"><div class="stat-card__label">Doanh thu thuần</div><div class="stat-card__value price" style="font-size:1.55rem;">' + Store.formatVND(stats.total_revenue) + '</div><div class="muted" style="font-size:0.72rem;margin-top:0.2rem;">Quỹ 2% đủ điều kiện: ' + Store.formatVND(stats.fund_2pct_eligible || 0) + '</div></div>' +
        '<div class="stat-card"><div class="stat-card__label">Chờ xử lý hoàn tiền</div><div class="stat-card__value price" style="color:' + (stats.pending_refunds > 0 ? 'var(--status-error)' : 'inherit') + ';">' + (stats.pending_refunds || 0) + '</div></div>' +
        '<div class="stat-card"><div class="stat-card__label">Sản phẩm đang bán · RAG</div><div class="stat-card__value price" style="font-size:1.55rem;">' + stats.active_products + ' / ' + stats.total_products + '</div><div class="muted" style="font-size:0.72rem;margin-top:0.2rem;">' + stats.total_chats + ' lượt hỏi Chatbot</div></div>';
    }

    async function loadOrders() {
      const filterEl = document.getElementById('admin-order-filter');
      const status = filterEl ? filterEl.value : 'all';
      const data = await API.adminRequest('/api/admin/orders?status=' + encodeURIComponent(status), {}, token);
      cachedOrders = data.orders || [];
      const tbody = document.getElementById('admin-orders-tbody');
      if (!tbody) return;

      if (!cachedOrders.length) {
        tbody.innerHTML = '<tr><td colspan="5" class="muted" style="text-align:center;padding:2rem;">Chưa có đơn hàng nào ở trạng thái này.</td></tr>';
        return;
      }

      tbody.innerHTML = cachedOrders.map(function (o) {
        const count = (o.items || []).reduce(function (s, i) { return s + (i.qty || 0); }, 0);
        const payCls = (o.payment_status === 'paid' || o.payment_status === 'refunded')
          ? 'status-pill--completed'
          : (o.payment_status === 'failed'
            ? 'status-pill--cancelled'
            : (o.payment_status === 'verifying' ? 'status-pill--crafting' : 'status-pill--pending'));
        const emailLabels = { sent: 'Đã gửi mail', skipped: 'Chưa cấu hình mail', failed: 'Lỗi gửi mail', pending: 'Đang chờ mail' };
        const canConfirmPay = o.payment_status !== 'paid' && o.payment_status !== 'refund_pending' && o.payment_status !== 'refunded' && o.status !== 'cancelled';
        const needsRefundAction = o.refund_status === 'pending' || o.refund_status === 'requested';
        const refNote = o.payment_ref && o.payment_status === 'verifying'
          ? '<div class="muted" style="font-size:0.7rem;color:var(--accent-secondary);margin-bottom:0.35rem;">' + Store.escapeHTML(o.payment_ref) + '</div>'
          : '';
        const refundPill = (o.refund_status && o.refund_status !== 'none')
          ? '<span class="status-pill ' + (o.refund_status === 'refunded' ? 'status-pill--completed' : (o.refund_status === 'rejected' ? 'status-pill--cancelled' : 'status-pill--pending')) + '">' + Store.escapeHTML(o.refund_status_label || o.refund_status) + '</span>'
          : '';
        const isPriorityVerify = o.status !== 'cancelled' && o.payment_status === 'verifying';
        const rowStyle = isPriorityVerify ? ' style="background-color:rgba(216,185,138,0.18);"' : '';
        const priorityTag = isPriorityVerify
          ? '<span class="status-pill status-pill--pending" style="margin-left:0.35rem;font-size:0.65rem;">Ưu tiên duyệt</span>'
          : '';
        return (
          '<tr' + rowStyle + '>' +
            '<td><strong><a href="track.html?code=' + encodeURIComponent(o.order_code) + '" target="_blank" style="text-decoration:underline;">' + Store.escapeHTML(o.order_code) + '</a></strong>' + priorityTag + '<div class="muted" style="font-size:var(--text-xs);">' + count + ' sp · ' + Store.escapeHTML(o.payment_method.toUpperCase()) + ' · ' + (o.shipping_method === 'crate' ? 'Gia cố' : 'Tiêu chuẩn') + '</div>' + (o.cancel_reason ? '<div class="muted" style="font-size:0.7rem;color:var(--status-error);">Hủy: ' + Store.escapeHTML(o.cancel_reason) + '</div>' : '') + '</td>' +
            '<td>' + Store.escapeHTML(o.customer_name) + '<div class="muted" style="font-size:var(--text-xs);">' + Store.escapeHTML(o.customer_phone) + ' · ' + Store.escapeHTML(o.customer_email) + '</div></td>' +
            '<td class="price" style="font-weight:600;">' + Store.formatVND(o.total) + '</td>' +
            '<td>' +
              '<div style="display:flex;gap:0.35rem;flex-wrap:wrap;margin-bottom:0.4rem;">' +
                '<span class="status-pill ' + payCls + '">' + Store.escapeHTML(o.payment_status_label || o.payment_status) + '</span>' +
                refundPill +
                '<span class="status-pill status-pill--crafting" title="' + Store.escapeHTML(o.email_error || '') + '">' + Store.escapeHTML(emailLabels[o.email_status] || o.email_status) + '</span>' +
              '</div>' +
              refNote +
              '<div style="display:flex;gap:0.35rem;flex-wrap:wrap;">' +
                (canConfirmPay ? '<button type="button" class="btn btn-accent btn-sm js-confirm-pay" data-code="' + Store.escapeHTML(o.order_code) + '" style="padding:0.25rem 0.55rem;font-size:0.7rem;">Xác nhận thu tiền</button>' : '') +
                (needsRefundAction ? '<button type="button" class="btn btn-primary btn-sm js-open-refund" data-code="' + Store.escapeHTML(o.order_code) + '" style="padding:0.25rem 0.55rem;font-size:0.7rem;background:var(--status-error);border-color:var(--status-error);">Xử lý hoàn tiền</button>' : '') +
                '<button type="button" class="btn btn-secondary btn-sm js-resend-email" data-code="' + Store.escapeHTML(o.order_code) + '" style="padding:0.25rem 0.55rem;font-size:0.7rem;">Gửi lại mail</button>' +
              '</div>' +
            '</td>' +
            '<td>' +
              '<select class="select js-order-status" data-code="' + Store.escapeHTML(o.order_code) + '" style="padding:0.42rem 0.6rem;font-size:var(--text-xs);min-width:170px;">' +
                '<option value="pending"' + (o.status === 'pending' ? ' selected' : '') + '>Chờ xác nhận</option>' +
                '<option value="crafting"' + (o.status === 'crafting' ? ' selected' : '') + '>Kiểm hàng và đóng gói 3 lớp</option>' +
                '<option value="shipping"' + (o.status === 'shipping' ? ' selected' : '') + '>Đang vận chuyển</option>' +
                '<option value="completed"' + (o.status === 'completed' ? ' selected' : '') + '>Hoàn tất</option>' +
                '<option value="cancelled"' + (o.status === 'cancelled' ? ' selected' : '') + '>Đã hủy (hoàn kho)</option>' +
              '</select>' +
            '</td>' +
          '</tr>'
        );
      }).join('');
    }

    async function loadProducts() {
      const data = await API.adminRequest('/api/admin/products', {}, token);
      cachedProducts = data.products || [];
      const tbody = document.getElementById('admin-products-tbody');
      if (!tbody) return;

      tbody.innerHTML = cachedProducts.map(function (p) {
        return (
          '<tr>' +
            '<td style="display:flex;align-items:center;gap:0.75rem;">' +
              '<img src="' + Store.escapeHTML(p.image) + '" alt="' + Store.escapeHTML(p.name) + '" style="width:42px;height:52px;object-fit:cover;border-radius:2px;">' +
              '<div><strong>' + Store.escapeHTML(p.name) + '</strong><div class="muted" style="font-size:var(--text-xs);">' + Store.escapeHTML(p.category) + '</div></div>' +
            '</td>' +
            '<td><code>' + Store.escapeHTML(p.sku) + '</code></td>' +
            '<td class="price">' + Store.formatVND(p.price) + '</td>' +
            '<td class="price" style="font-weight:600;color:' + (p.stock <= 0 ? 'var(--status-error)' : 'inherit') + ';">' + p.stock + '</td>' +
            '<td><span class="status-pill ' + (p.isActive ? 'status-pill--completed' : 'status-pill--cancelled') + '">' + (p.isActive ? 'Đang bán' : 'Đã ẩn') + '</span></td>' +
            '<td style="white-space:nowrap;">' +
              '<button type="button" class="btn btn-secondary btn-sm js-edit-product" data-id="' + Store.escapeHTML(p.id) + '" style="margin-right:0.35rem;">Sửa</button>' +
              '<button type="button" class="btn btn-secondary btn-sm js-toggle-product" data-id="' + Store.escapeHTML(p.id) + '" data-active="' + (p.isActive ? '1' : '0') + '">' + (p.isActive ? 'Ẩn' : 'Hiện lại') + '</button>' +
            '</td>' +
          '</tr>'
        );
      }).join('');
    }

    async function loadChatLogs() {
      const data = await API.adminRequest('/api/admin/chat-logs?limit=30', {}, token);
      const wrap = document.getElementById('admin-chat-logs');
      if (!wrap) return;

      if (!data.logs.length) {
        wrap.innerHTML = '<div class="empty-state"><p class="muted">Chưa có lượt hỏi Chatbot RAG nào. Hãy thử mở khung chat ở góc phải dưới trang chủ!</p></div>';
        return;
      }

      wrap.innerHTML = data.logs.map(function (log) {
        const sources = (log.retrieved_sources || []).map(function (s) {
          return '<span class="chat-rag-pill" style="margin-right:0.3rem;">' + Store.escapeHTML(s) + '</span>';
        }).join('');
        return (
          '<article class="chat-log-card">' +
            '<div style="display:flex;justify-content:space-between;gap:0.75rem;flex-wrap:wrap;font-size:var(--text-xs);color:var(--ink-muted);margin-bottom:0.45rem;">' +
              '<span>Phiên: <strong>' + Store.escapeHTML(log.session_id) + '</strong></span>' +
              '<span>Provider: <strong>' + Store.escapeHTML(log.provider_used) + '</strong> · ' + Store.escapeHTML(log.retrieval_mode) + ' · ' + log.latency_ms + 'ms</span>' +
            '</div>' +
            '<div style="font-weight:500;margin-bottom:0.35rem;">Khách: ' + Store.escapeHTML(log.user_message) + '</div>' +
            '<div class="muted" style="font-size:var(--text-sm);white-space:pre-line;margin-bottom:0.55rem;">AI: ' + Store.escapeHTML(log.assistant_reply) + '</div>' +
            '<div>' + sources + '</div>' +
          '</article>'
        );
      }).join('');
    }

    async function loadAISettings() {
      const [cfg, health] = await Promise.all([
        API.adminRequest('/api/admin/ai-settings', {}, token),
        API.adminRequest('/api/health', {}, '')
      ]);
      const provSel = document.getElementById('ai-provider-select');
      const urlInp = document.getElementById('ai-ollama-url');
      const healthBox = document.getElementById('admin-rag-health-box');
      if (provSel) provSel.value = cfg.llm_provider || 'auto';
      if (urlInp) urlInp.value = cfg.ollama_base_url || '';
      if (healthBox && health && health.rag) {
        healthBox.innerHTML =
          '<strong>Trạng thái RAG hiện tại:</strong> ' +
          health.rag.total_chunks + ' chunks (' + health.rag.product_chunks + ' sản phẩm + ' + health.rag.guide_chunks + ' tài liệu decor) · ' +
          'Vector Embedding (<code>' + Store.escapeHTML(cfg.ollama_embed_model) + '</code>): <strong>' + (health.rag.has_vectors ? 'Đang bật (Hybrid Vector + BM25)' : 'BM25 + Lọc cấu trúc') + '</strong> · ' +
          'Chat Model: <code>' + Store.escapeHTML(cfg.ollama_chat_model) + '</code> · ' +
          'Groq dự phòng: <strong>' + (cfg.groq_configured === 'true' ? 'Đã gắn Key' : 'Chưa gắn') + '</strong>';
      }
    }

    async function loadPaymentSettings() {
      const cfg = await API.adminRequest('/api/admin/payment-settings', {}, token);
      const bankSel = document.getElementById('vq-bank-select');
      const customWrap = document.getElementById('vq-bank-custom-wrap');
      const customInp = document.getElementById('vq-bank-custom');
      const accNoInp = document.getElementById('vq-account-no');
      const accNameInp = document.getElementById('vq-account-name');
      const tplSel = document.getElementById('vq-template');
      if (!bankSel) return;

      const bankId = (cfg.vietqr_bank_id || 'VCB').toUpperCase();
      const hasOption = Array.from(bankSel.options).some(function (o) { return o.value === bankId && o.value !== 'OTHER'; });
      if (hasOption) {
        bankSel.value = bankId;
        if (customWrap) customWrap.style.display = 'none';
      } else {
        bankSel.value = 'OTHER';
        if (customWrap) customWrap.style.display = 'block';
        if (customInp) customInp.value = bankId;
      }
      if (accNoInp) accNoInp.value = cfg.vietqr_account_no || '';
      if (accNameInp) accNameInp.value = cfg.vietqr_account_name || '';
      if (tplSel) tplSel.value = cfg.vietqr_template || 'compact2';
      updateVietqrPreview();
    }

    function getSelectedBankId() {
      const bankSel = document.getElementById('vq-bank-select');
      const customInp = document.getElementById('vq-bank-custom');
      if (!bankSel) return 'VCB';
      if (bankSel.value === 'OTHER') {
        return ((customInp && customInp.value) || '').trim().toUpperCase();
      }
      return bankSel.value;
    }

    function updateVietqrPreview() {
      const img = document.getElementById('vq-preview-img');
      const cap = document.getElementById('vq-preview-caption');
      const accNoInp = document.getElementById('vq-account-no');
      const accNameInp = document.getElementById('vq-account-name');
      const tplSel = document.getElementById('vq-template');
      if (!img) return;
      const bankId = getSelectedBankId() || 'VCB';
      const accNo = ((accNoInp && accNoInp.value) || '').replace(/[\s.-]/g, '');
      const accName = ((accNameInp && accNameInp.value) || '').trim().toUpperCase();
      const tpl = (tplSel && tplSel.value) || 'compact2';
      if (accNo.length >= 4 && bankId.length >= 2) {
        img.src =
          'https://img.vietqr.io/image/' +
          encodeURIComponent(bankId) + '-' + encodeURIComponent(accNo) + '-' + encodeURIComponent(tpl) +
          '.png?amount=10000&addInfo=TEST-TRUCLAM&accountName=' + encodeURIComponent(accName);
      }
      if (cap) {
        cap.textContent = bankId + ' · ' + (accNo || '-') + (accName ? ' · ' + accName : '');
      }
    }

    async function hydrateAll() {
      try {
        await Promise.all([loadStats(), loadOrders(), loadProducts(), loadChatLogs(), loadAISettings(), loadPaymentSettings()]);
        showView(true);
      } catch (err) {
        if (err && err.status === 401) {
          setToken('');
          showView(false);
        } else {
          showToast((err && err.message) || 'Không thể tải dữ liệu quản trị.', 'error');
        }
      }
    }

    // Login & Logout
    if (loginForm) {
      loginForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        if (loginErr) loginErr.textContent = '';
        const u = document.getElementById('admin-username').value.trim();
        const p = document.getElementById('admin-password').value;
        try {
          const res = await API.adminRequest('/api/admin/login', {
            method: 'POST',
            body: { username: u, password: p }
          });
          setToken(res.token);
          showToast('Đăng nhập quản trị thành công!', 'success');
          await hydrateAll();
        } catch (err) {
          if (loginErr) loginErr.textContent = (err && err.message) || 'Đăng nhập thất bại.';
        }
      });
    }

    if (logoutBtn) {
      logoutBtn.addEventListener('click', function () {
        setToken('');
        showView(false);
        showToast('Đã đăng xuất quản trị.', 'info');
      });
    }

    if (revokeDeviceBtn) {
      revokeDeviceBtn.addEventListener('click', async function () {
        if (!window.confirm('Thu hồi quyền mở trang quản trị trên trình duyệt máy này? Sau khi khóa, máy này sẽ nhận 404 khi vào trang Admin cho tới khi kích hoạt lại bằng link bí mật.')) {
          return;
        }
        try {
          await API.adminRequest('/api/admin/device-revoke', { method: 'POST' }, token);
        } catch (_e) {}
        setToken('');
        window.location.href = 'index.html';
      });
    }

    // Tabs
    document.querySelectorAll('.admin-tabs .filter-tab').forEach(function (tab) {
      tab.addEventListener('click', function () {
        const target = tab.getAttribute('data-tab');
        document.querySelectorAll('.admin-tabs .filter-tab').forEach(function (t) { t.classList.toggle('is-active', t === tab); });
        document.querySelectorAll('.admin-panel').forEach(function (p) { p.classList.toggle('is-active', p.id === 'panel-' + target); });
      });
    });

    // Order filter & status update
    const orderFilter = document.getElementById('admin-order-filter');
    if (orderFilter) orderFilter.addEventListener('change', loadOrders);

    document.addEventListener('change', async function (e) {
      const sel = e.target.closest('.js-order-status');
      if (!sel) return;
      const code = sel.getAttribute('data-code');
      const status = sel.value;
      try {
        await API.adminRequest('/api/admin/orders/' + encodeURIComponent(code), {
          method: 'PATCH',
          body: { status: status }
        }, token);
        showToast('Đã cập nhật trạng thái đơn ' + code, 'success');
        await Promise.all([loadStats(), loadProducts()]);
      } catch (err) {
        showToast((err && err.message) || 'Lỗi cập nhật đơn hàng.', 'error');
        loadOrders();
      }
    });

    // Product Add/Edit Modal
    const modalBackdrop = document.getElementById('product-modal-backdrop');
    const productForm = document.getElementById('admin-product-form');
    const pmErr = document.getElementById('pm-error');

    function openProductModal(product) {
      const isEdit = Boolean(product);
      document.getElementById('product-modal-title').textContent = isEdit ? 'Chỉnh sửa tác phẩm' : 'Thêm tác phẩm mới';
      document.getElementById('pm-id').value = isEdit ? product.id : '';
      document.getElementById('pm-name').value = isEdit ? product.name : '';
      const skuEl = document.getElementById('pm-sku');
      skuEl.value = isEdit ? product.sku : '';
      skuEl.disabled = isEdit;
      const catEl = document.getElementById('pm-category');
      catEl.value = isEdit ? product.category : 'den-dieu-khac';
      catEl.disabled = isEdit;
      document.getElementById('pm-badge').value = isEdit && product.badge ? product.badge : '';
      document.getElementById('pm-price').value = isEdit ? product.price : 1850000;
      document.getElementById('pm-stock').value = isEdit ? product.stock : 15;
      document.getElementById('pm-dimensions').value = isEdit ? product.dimensions : 'Ø 45 × C 38 cm';
      const presetEl = document.getElementById('pm-image-preset');
      const urlEl = document.getElementById('pm-image-url');
      if (isEdit && product.image.startsWith('assets/images/')) {
        presetEl.value = product.image;
        urlEl.value = '';
      } else if (isEdit) {
        urlEl.value = product.image;
      } else {
        urlEl.value = '';
      }
      document.getElementById('pm-desc').value = isEdit ? product.shortDesc : '';
      if (pmErr) pmErr.textContent = '';
      if (modalBackdrop) modalBackdrop.classList.add('is-open');
    }

    function closeProductModal() {
      if (modalBackdrop) modalBackdrop.classList.remove('is-open');
    }

    const openAddBtn = document.getElementById('open-add-product-btn');
    if (openAddBtn) openAddBtn.addEventListener('click', function () { openProductModal(null); });
    const closeModalBtn = document.getElementById('close-product-modal');
    if (closeModalBtn) closeModalBtn.addEventListener('click', closeProductModal);
    const cancelModalBtn = document.getElementById('cancel-product-modal');
    if (cancelModalBtn) cancelModalBtn.addEventListener('click', closeProductModal);

    const refundModalBackdrop = document.getElementById('refund-modal-backdrop');
    const refundForm = document.getElementById('admin-refund-form');
    const rfErr = document.getElementById('rf-error');

    function openRefundModal(order) {
      if (!refundModalBackdrop || !order) return;
      document.getElementById('refund-modal-title').textContent = 'Xử lý hoàn tiền đơn ' + order.order_code;
      document.getElementById('rf-order-code').value = order.order_code;
      document.getElementById('rf-ref').value = order.refund_ref || '';
      document.getElementById('rf-note').value = order.refund_note || '';
      if (rfErr) rfErr.textContent = '';

      const bank = order.refund_bank_info || {};
      const bankLine = bank.bank_id
        ? 'Tài khoản nhận hoàn: ' + Store.escapeHTML(bank.bank_id) + ' · ' + Store.escapeHTML(bank.account_no || '') + ' · ' + Store.escapeHTML(bank.account_name || '')
        : 'Khách chưa cung cấp tài khoản nhận hoàn tiền.';

      document.getElementById('refund-modal-summary').innerHTML =
        '<div>Khách hàng: <strong>' + Store.escapeHTML(order.customer_name) + '</strong> (' + Store.escapeHTML(order.customer_phone) + ')</div>' +
        '<div>Số tiền hoàn: <strong class="price">' + Store.formatVND(order.refund_amount || order.total) + '</strong> · Trạng thái: ' + Store.escapeHTML(order.refund_status_label || order.refund_status) + '</div>' +
        '<div>Lý do: ' + Store.escapeHTML(order.refund_reason || order.cancel_reason || 'Không ghi chú') + '</div>' +
        '<div>' + bankLine + '</div>';

      const qrWrap = document.getElementById('refund-modal-qr-wrap');
      const qrImg = document.getElementById('refund-modal-qr-img');
      if (order.refund_qr_url && qrWrap && qrImg) {
        qrImg.src = order.refund_qr_url;
        qrWrap.style.display = 'block';
      } else if (qrWrap) {
        qrWrap.style.display = 'none';
      }

      const rejectBtn = document.getElementById('rf-reject-btn');
      if (rejectBtn) rejectBtn.style.display = order.refund_status === 'requested' ? 'inline-flex' : 'none';
      refundModalBackdrop.classList.add('is-open');
    }

    function closeRefundModal() {
      if (refundModalBackdrop) refundModalBackdrop.classList.remove('is-open');
    }

    const closeRefundBtn = document.getElementById('close-refund-modal');
    if (closeRefundBtn) closeRefundBtn.addEventListener('click', closeRefundModal);

    async function submitRefundAction(action) {
      const code = document.getElementById('rf-order-code').value;
      if (rfErr) rfErr.textContent = '';
      try {
        const res = await API.adminRequest('/api/admin/orders/' + encodeURIComponent(code) + '/refund', {
          method: 'POST',
          body: {
            action: action,
            refund_ref: document.getElementById('rf-ref').value.trim() || null,
            refund_note: document.getElementById('rf-note').value.trim() || null,
            send_email: true
          }
        }, token);
        showToast(
          action === 'approve'
            ? 'Đã xác nhận hoàn tiền đơn ' + code + ' (Email: ' + res.email_status + ')'
            : 'Đã từ chối yêu cầu hoàn tiền đơn ' + code + ' (Email: ' + res.email_status + ')',
          action === 'approve' ? 'success' : 'info'
        );
        closeRefundModal();
        await Promise.all([loadOrders(), loadStats()]);
      } catch (err) {
        if (rfErr) rfErr.textContent = (err && err.message) || 'Không thể xử lý yêu cầu hoàn tiền.';
      }
    }

    if (refundForm) {
      refundForm.addEventListener('submit', function (e) {
        e.preventDefault();
        submitRefundAction('approve');
      });
    }
    const rfRejectBtn = document.getElementById('rf-reject-btn');
    if (rfRejectBtn) {
      rfRejectBtn.addEventListener('click', function () {
        submitRefundAction('reject');
      });
    }

    document.addEventListener('click', async function (e) {
      const openRefundBtn = e.target.closest('.js-open-refund');
      if (openRefundBtn) {
        const code = openRefundBtn.getAttribute('data-code');
        const found = cachedOrders.find(function (o) { return o.order_code === code; });
        if (found) openRefundModal(found);
        return;
      }
      const confirmPayBtn = e.target.closest('.js-confirm-pay');
      if (confirmPayBtn) {
        const code = confirmPayBtn.getAttribute('data-code');
        confirmPayBtn.disabled = true;
        try {
          const res = await API.adminRequest('/api/admin/orders/' + encodeURIComponent(code) + '/payment', {
            method: 'PATCH',
            body: { payment_status: 'paid', send_email: true }
          }, token);
          showToast('Đã xác nhận thu tiền đơn ' + code + ' (Email: ' + res.email_status + ')', 'success');
          await Promise.all([loadOrders(), loadStats()]);
        } catch (err) {
          showToast((err && err.message) || 'Không thể xác nhận thanh toán.', 'error');
          confirmPayBtn.disabled = false;
        }
        return;
      }
      const resendBtn = e.target.closest('.js-resend-email');
      if (resendBtn) {
        const code = resendBtn.getAttribute('data-code');
        resendBtn.disabled = true;
        try {
          const res = await API.adminRequest('/api/admin/orders/' + encodeURIComponent(code) + '/resend-email', {
            method: 'POST'
          }, token);
          showToast(
            res.email_status === 'sent'
              ? 'Đã gửi lại email xác nhận cho đơn ' + code + '!'
              : 'Email trạng thái: ' + res.email_status + (res.email_error ? ' (' + res.email_error + ')' : ''),
            res.email_status === 'sent' ? 'success' : 'info'
          );
          await loadOrders();
        } catch (err) {
          showToast((err && err.message) || 'Lỗi gửi lại email.', 'error');
          resendBtn.disabled = false;
        }
        return;
      }
      const editBtn = e.target.closest('.js-edit-product');
      if (editBtn) {
        const pid = editBtn.getAttribute('data-id');
        const found = cachedProducts.find(function (p) { return p.id === pid; });
        if (found) openProductModal(found);
        return;
      }
      const toggleBtn = e.target.closest('.js-toggle-product');
      if (toggleBtn) {
        const pid = toggleBtn.getAttribute('data-id');
        const currentlyActive = toggleBtn.getAttribute('data-active') === '1';
        try {
          if (currentlyActive) {
            await API.adminRequest('/api/admin/products/' + encodeURIComponent(pid), { method: 'DELETE' }, token);
            showToast('Đã ẩn tác phẩm & cập nhật bộ nhớ RAG', 'info');
          } else {
            await API.adminRequest('/api/admin/products/' + encodeURIComponent(pid), {
              method: 'PATCH',
              body: { is_active: true }
            }, token);
            showToast('Đã hiện lại tác phẩm & cập nhật RAG', 'success');
          }
          await Promise.all([loadProducts(), loadStats(), loadAISettings()]);
        } catch (err) {
          showToast((err && err.message) || 'Lỗi cập nhật sản phẩm.', 'error');
        }
      }
    });

    if (productForm) {
      productForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        if (pmErr) pmErr.textContent = '';
        const editId = document.getElementById('pm-id').value;
        const customUrl = document.getElementById('pm-image-url').value.trim();
        const chosenImage = customUrl || document.getElementById('pm-image-preset').value;
        const badgeVal = document.getElementById('pm-badge').value || null;

        try {
          if (editId) {
            await API.adminRequest('/api/admin/products/' + encodeURIComponent(editId), {
              method: 'PATCH',
              body: {
                name: document.getElementById('pm-name').value.trim(),
                base_price: parseInt(document.getElementById('pm-price').value, 10),
                stock: parseInt(document.getElementById('pm-stock').value, 10),
                badge: badgeVal,
                dimensions: document.getElementById('pm-dimensions').value.trim(),
                image: chosenImage,
                short_desc: document.getElementById('pm-desc').value.trim()
              }
            }, token);
            showToast('Đã cập nhật tác phẩm & đồng bộ RAG!', 'success');
          } else {
            await API.adminRequest('/api/admin/products', {
              method: 'POST',
              body: {
                sku: document.getElementById('pm-sku').value.trim(),
                name: document.getElementById('pm-name').value.trim(),
                category_slug: document.getElementById('pm-category').value,
                base_price: parseInt(document.getElementById('pm-price').value, 10),
                stock: parseInt(document.getElementById('pm-stock').value, 10),
                badge: badgeVal,
                dimensions: document.getElementById('pm-dimensions').value.trim(),
                image: chosenImage,
                short_desc: document.getElementById('pm-desc').value.trim()
              }
            }, token);
            showToast('Đã thêm tác phẩm mới & đồng bộ RAG!', 'success');
          }
          closeProductModal();
          await Promise.all([loadProducts(), loadStats(), loadAISettings()]);
        } catch (err) {
          if (pmErr) pmErr.textContent = (err && err.message) || 'Không thể lưu tác phẩm.';
        }
      });
    }

    const refreshChatsBtn = document.getElementById('refresh-chats-btn');
    if (refreshChatsBtn) refreshChatsBtn.addEventListener('click', loadChatLogs);

    // VietQR Payment Settings Form + Live Preview
    const vqForm = document.getElementById('admin-vietqr-form');
    const vqFeedback = document.getElementById('admin-vietqr-feedback');
    const vqBankSel = document.getElementById('vq-bank-select');
    const vqCustomWrap = document.getElementById('vq-bank-custom-wrap');
    if (vqBankSel) {
      vqBankSel.addEventListener('change', function () {
        if (vqCustomWrap) vqCustomWrap.style.display = vqBankSel.value === 'OTHER' ? 'block' : 'none';
        updateVietqrPreview();
      });
    }
    ['vq-bank-custom', 'vq-account-no', 'vq-account-name', 'vq-template'].forEach(function (id) {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener('input', updateVietqrPreview);
        el.addEventListener('change', updateVietqrPreview);
      }
    });
    if (vqForm) {
      vqForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        if (vqFeedback) vqFeedback.textContent = '';
        const btn = document.getElementById('admin-vietqr-save-btn');
        if (btn) {
          btn.disabled = true;
          btn.textContent = 'Đang lưu...';
        }
        try {
          await API.adminRequest('/api/admin/payment-settings', {
            method: 'PATCH',
            body: {
              bank_id: getSelectedBankId(),
              account_no: document.getElementById('vq-account-no').value.trim(),
              account_name: document.getElementById('vq-account-name').value.trim(),
              template: document.getElementById('vq-template').value
            }
          }, token);
          showToast('Đã lưu tài khoản VietQR nhận tiền mới!', 'success');
          await loadPaymentSettings();
        } catch (err) {
          if (vqFeedback) vqFeedback.textContent = (err && err.message) || 'Thông tin tài khoản VietQR chưa hợp lệ.';
        } finally {
          if (btn) {
            btn.disabled = false;
            btn.textContent = 'Lưu tài khoản VietQR';
          }
        }
      });
    }

    // AI / Tunnel Settings Form
    const aiForm = document.getElementById('admin-ai-form');
    const aiFeedback = document.getElementById('admin-ai-feedback');
    if (aiForm) {
      aiForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        if (aiFeedback) aiFeedback.textContent = '';
        const btn = document.getElementById('admin-ai-save-btn');
        if (btn) {
          btn.disabled = true;
          btn.textContent = 'Đang lưu & đồng bộ Vector RAG...';
        }
        try {
          await API.adminRequest('/api/admin/ai-settings', {
            method: 'PATCH',
            body: {
              llm_provider: document.getElementById('ai-provider-select').value,
              ollama_base_url: document.getElementById('ai-ollama-url').value.trim()
            }
          }, token);
          showToast('Đã lưu cấu hình AI & đồng bộ lại chỉ mục RAG!', 'success');
          await loadAISettings();
        } catch (err) {
          if (aiFeedback) aiFeedback.textContent = (err && err.message) || 'URL không hợp lệ.';
        } finally {
          if (btn) {
            btn.disabled = false;
            btn.textContent = 'Lưu & Đồng bộ Vector RAG';
          }
        }
      });
    }

    if (token) {
      hydrateAll();
    } else {
      showView(false);
    }
  });
})();
