(function () {
  document.addEventListener('DOMContentLoaded', async function () {
    if (window.TrucLam.API) {
      await window.TrucLam.API.loadCatalog();
    }
    const Store = window.TrucLam.Store;
    const UI = window.TrucLam.UI;
    const API = window.TrucLam.API;

    UI.init('policy');

    const statsEl = document.getElementById('policy-fund-stats');
    const tbodyEl = document.getElementById('policy-fund-tbody');
    if (!statsEl || !tbodyEl) return;

    try {
      const data = await API.getFundSummary();
      const disbursableFund = typeof data.fund_2pct_disbursable === 'number' ? data.fund_2pct_disbursable : data.fund_2pct_total;
      const pending7dCount = typeof data.pending_7d_orders_count === 'number' ? data.pending_7d_orders_count : 0;
      statsEl.innerHTML =
        '<div class="stat-card"><div class="stat-card__label">Đơn đủ điều kiện giải ngân (> 7 ngày)</div><div class="stat-card__value price">' + (data.disbursable_orders_count || 0) + '</div></div>' +
        '<div class="stat-card"><div class="stat-card__label">Quỹ 2% sẵn sàng giải ngân</div><div class="stat-card__value price" style="font-size:1.55rem;color:var(--accent-secondary);">' + Store.formatVND(disbursableFund) + '</div></div>' +
        '<div class="stat-card"><div class="stat-card__label">Đang trong hạn đổi trả 7 ngày</div><div class="stat-card__value price">' + pending7dCount + ' đơn</div></div>' +
        '<div class="stat-card"><div class="stat-card__label">Đơn loại trừ (hủy / hoàn)</div><div class="stat-card__value price">' + data.excluded_orders_count + '</div></div>';

      const list = data.eligible_orders || [];
      if (!list.length) {
        tbodyEl.innerHTML = '<tr><td colspan="5" class="muted" style="text-align:center;padding:1.5rem;">Chưa có đơn hàng hoàn tất trong kỳ hiện tại.</td></tr>';
        return;
      }

      tbodyEl.innerHTML = list.map(function (row) {
        let dt = row.recorded_at || '';
        try { dt = new Date(dt).toLocaleDateString('vi-VN'); } catch (_e) {}
        const stageBadge = row.fund_stage === 'disbursable'
          ? '<span class="status-pill status-pill--completed">Đủ điều kiện giải ngân</span>'
          : '<span class="status-pill status-pill--crafting">Chờ qua hạn đổi trả 7 ngày</span>';
        return (
          '<tr>' +
            '<td><strong>' + Store.escapeHTML(row.order_code) + '</strong></td>' +
            '<td>' + Store.escapeHTML(dt) + '</td>' +
            '<td>' + stageBadge + '</td>' +
            '<td class="price">' + Store.formatVND(row.total) + '</td>' +
            '<td class="price" style="font-weight:600;color:var(--accent-secondary);">' + Store.formatVND(row.fund_contribution) + '</td>' +
          '</tr>'
        );
      }).join('');
    } catch (_err) {
      statsEl.innerHTML = '<p class="muted" style="font-size:var(--text-sm);">Số liệu sao kê tự động hiển thị khi truy cập qua máy chủ Nếp Tre.</p>';
      tbodyEl.innerHTML = '<tr><td colspan="5" class="muted" style="text-align:center;padding:1.5rem;">Không thể tải bảng kê trực tiếp ở chế độ ngoại tuyến.</td></tr>';
    }
  });
})();
