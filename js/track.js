(function () {
  document.addEventListener('DOMContentLoaded', async function () {
    if (window.TrucLam.API) {
      await window.TrucLam.API.loadCatalog();
    }
    const Store = window.TrucLam.Store;
    const UI = window.TrucLam.UI;
    const API = window.TrucLam.API;

    UI.init('track');

    const STEPS = [
      { key: 'pending', label: 'Chờ xác nhận' },
      { key: 'crafting', label: 'Kiểm hàng và đóng gói 3 lớp' },
      { key: 'shipping', label: 'Đang giao hàng' },
      { key: 'completed', label: 'Hoàn tất' }
    ];

    const SHIPPING_LABELS = {
      standard: 'Giao tiêu chuẩn, đóng gói 3 lớp',
      crate: 'Đóng gói gia cố bảo vệ'
    };

    const PAYMENT_LABELS = {
      cod: 'Thanh toán khi nhận hàng (COD)',
      bank: 'Chuyển khoản ngân hàng (VietQR)',
      vnpay: 'Thanh toán trực tuyến VNPay',
      card: 'Thẻ quốc tế'
    };

    const form = document.getElementById('track-form');
    const input = document.getElementById('track-code-input');
    const resultEl = document.getElementById('track-result');

    function formatDateVN(iso) {
      try {
        return new Date(iso).toLocaleString('vi-VN');
      } catch (_e) {
        return iso || '';
      }
    }

    function renderOrder(order) {
      if (!resultEl) return;
      const isCancelled = order.status === 'cancelled';
      const currentIdx = STEPS.findIndex(function (s) { return s.key === order.status; });

      const timelineHTML = isCancelled
        ? '<div class="track-cancelled-banner">Đơn hàng này đã bị hủy. Số lượng tồn kho đã được hoàn lại vào kho Nếp Tre.</div>'
        : '<div class="track-timeline" aria-label="Tiến độ xử lý đơn hàng">' +
            STEPS.map(function (step, idx) {
              const cls = idx < currentIdx ? ' is-done' : (idx === currentIdx ? ' is-current' : '');
              return (
                '<div class="track-step' + cls + '">' +
                  '<span class="track-step__dot">' + (idx <= currentIdx ? '✓' : (idx + 1)) + '</span>' +
                  '<span class="track-step__label">' + Store.escapeHTML(step.label) + '</span>' +
                '</div>'
              );
            }).join('') +
          '</div>';

      const itemsHTML = (order.items || []).map(function (it) {
        return (
          '<div class="summary-item">' +
            '<img src="' + Store.escapeHTML(it.image) + '" alt="' + Store.escapeHTML(it.name) + '">' +
            '<div>' +
              '<div class="summary-item__name">' + Store.escapeHTML(it.name) + '</div>' +
              '<div class="summary-item__meta">' + Store.escapeHTML(it.size_label) + ' · ' + Store.escapeHTML(it.finish_name) + ' × ' + it.qty + '</div>' +
            '</div>' +
            '<div class="price" style="font-size:var(--text-sm);">' + Store.formatVND(it.unit_price * it.qty) + '</div>' +
          '</div>'
        );
      }).join('');

      const payPillCls = order.payment_status === 'paid'
        ? 'status-pill--completed'
        : (order.payment_status === 'failed' ? 'status-pill--cancelled' : 'status-pill--pending');

      const vietqrHTML = order.vietqr
        ? '<div style="margin:0 0 1.5rem;padding:1.15rem;background:var(--bg-surface);border-radius:var(--radius-xs);text-align:center;">' +
            '<div style="font-size:var(--text-xs);letter-spacing:0.08em;text-transform:uppercase;color:var(--accent-primary);font-weight:600;margin-bottom:0.6rem;">Mã VietQR thanh toán cho đơn này</div>' +
            '<img src="' + Store.escapeHTML(order.vietqr.qr_url) + '" alt="VietQR ' + Store.escapeHTML(order.order_code) + '" style="width:200px;margin:0 auto 0.65rem;background:#fff;padding:6px;border-radius:4px;">' +
            '<div style="font-size:var(--text-xs);color:var(--ink-secondary);">' + Store.escapeHTML(order.vietqr.bank_id) + ' · <strong>' + Store.escapeHTML(order.vietqr.account_no) + '</strong> · Nội dung: <strong>' + Store.escapeHTML(order.vietqr.transfer_content) + '</strong></div>' +
          '</div>'
        : '';

      const retryHTML = order.can_retry_vnpay
        ? '<div style="margin-bottom:1.5rem;text-align:center;"><button type="button" class="btn btn-accent btn-sm" id="track-retry-vnpay" data-code="' + Store.escapeHTML(order.order_code) + '">Thanh toán lại qua VNPay</button></div>'
        : '';

      resultEl.innerHTML =
        '<article class="track-result-card">' +
          '<div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:1rem;padding-bottom:1.15rem;border-bottom:1px solid var(--border-subtle);">' +
            '<div>' +
              '<div class="muted" style="font-size:var(--text-xs);">Mã đơn hàng</div>' +
              '<h2 style="font-size:1.85rem;margin-top:0.15rem;">' + Store.escapeHTML(order.order_code) + '</h2>' +
              '<div class="muted" style="font-size:var(--text-xs);margin-top:0.2rem;">Đặt lúc: ' + Store.escapeHTML(formatDateVN(order.created_at)) + '</div>' +
            '</div>' +
            '<div style="display:flex;gap:0.45rem;flex-wrap:wrap;">' +
              '<span class="status-pill status-pill--' + Store.escapeHTML(order.status) + '">' + Store.escapeHTML(order.status_label) + '</span>' +
              '<span class="status-pill ' + payPillCls + '">' + Store.escapeHTML(order.payment_status_label || order.payment_status || '') + '</span>' +
            '</div>' +
          '</div>' +
          timelineHTML +
          vietqrHTML +
          retryHTML +
          '<dl class="confirmation-details">' +
            '<div><dt>Người nhận</dt><dd>' + Store.escapeHTML(order.customer_name) + ' · ' + Store.escapeHTML(order.customer_phone_masked) + '</dd></div>' +
            '<div><dt>Khu vực giao hàng</dt><dd>' + Store.escapeHTML(order.address_masked) + '</dd></div>' +
            '<div><dt>Vận chuyển</dt><dd>' + Store.escapeHTML(SHIPPING_LABELS[order.shipping_method] || order.shipping_method) + '</dd></div>' +
            '<div><dt>Thanh toán</dt><dd>' + Store.escapeHTML(PAYMENT_LABELS[order.payment_method] || order.payment_method) + '</dd></div>' +
          '</dl>' +
          '<h3 style="font-size:1.35rem;margin-bottom:0.85rem;">Danh sách sản phẩm</h3>' +
          '<div class="summary-items" style="max-height:none;">' + itemsHTML + '</div>' +
          '<div class="summary-totals">' +
            '<div class="summary-row"><span>Tạm tính</span><span class="price">' + Store.formatVND(order.totals.subtotal) + '</span></div>' +
            (order.totals.discount > 0
              ? '<div class="summary-row summary-row--discount"><span>Ưu đãi (' + Store.escapeHTML(order.voucher_code || '') + ')</span><span class="price">−' + Store.formatVND(order.totals.discount) + '</span></div>'
              : '') +
            '<div class="summary-row"><span>Vận chuyển tiêu chuẩn</span><span class="price">' + (order.totals.standard_fee === 0 ? 'Miễn phí' : Store.formatVND(order.totals.standard_fee)) + '</span></div>' +
            (order.totals.crate_fee > 0
              ? '<div class="summary-row"><span>Đóng gói gia cố bảo vệ</span><span class="price">' + Store.formatVND(order.totals.crate_fee) + '</span></div>'
              : '') +
            '<div class="summary-row summary-row--total"><span>Tổng thanh toán</span><span class="price">' + Store.formatVND(order.totals.total) + '</span></div>' +
          '</div>' +
        '</article>';
    }

    function renderError(message) {
      if (!resultEl) return;
      resultEl.innerHTML =
        '<div class="track-result-card" style="text-align:center;">' +
          '<p style="color:var(--status-error);font-weight:500;">' + Store.escapeHTML(message) + '</p>' +
        '</div>';
    }

    async function lookup(code) {
      const clean = String(code || '').trim().toUpperCase();
      if (!clean) return;
      if (input) input.value = clean;
      if (resultEl) {
        resultEl.innerHTML = '<div class="track-result-card" style="text-align:center;"><p class="muted">Đang tra cứu đơn hàng ' + Store.escapeHTML(clean) + '...</p></div>';
      }
      try {
        const data = await API.trackOrder(clean);
        renderOrder(data);
        try {
          window.history.replaceState(null, '', window.location.pathname + '?code=' + encodeURIComponent(clean));
        } catch (_e) {}
      } catch (err) {
        renderError((err && err.message) || 'Không tìm thấy đơn hàng.');
      }
    }

    if (form) {
      form.addEventListener('submit', function (e) {
        e.preventDefault();
        lookup(input ? input.value : '');
      });
    }

    document.addEventListener('click', async function (e) {
      const btn = e.target.closest('.js-track-sample');
      if (btn) {
        lookup(btn.getAttribute('data-code'));
        return;
      }
      const retryBtn = e.target.closest('#track-retry-vnpay');
      if (retryBtn) {
        retryBtn.disabled = true;
        try {
          const res = await API.retryVnpay(retryBtn.getAttribute('data-code'));
          window.location.href = res.payment_url;
        } catch (err) {
          UI.showToast((err && err.message) || 'Không thể thử thanh toán lại.', 'error');
          retryBtn.disabled = false;
        }
      }
    });

    const params = new URLSearchParams(window.location.search);
    const initialCode = params.get('code');
    if (initialCode) {
      lookup(initialCode);
    }
  });
})();
