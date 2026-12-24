(function () {
  document.addEventListener('DOMContentLoaded', async function () {
    if (window.TrucLam.API) {
      await window.TrucLam.API.loadCatalog();
    }
    const Store = window.TrucLam.Store;
    const UI = window.TrucLam.UI;
    const API = window.TrucLam.API;

    UI.init('checkout');

    const root = document.getElementById('payment-result-root');
    const params = new URLSearchParams(window.location.search);
    const code = (params.get('code') || '').trim().toUpperCase();
    const reason = (params.get('reason') || '').trim();

    const REASON_MESSAGES = {
      cancelled: 'Đơn hàng đã bị hủy trước khi thanh toán hoàn tất.',
      invalid_signature: 'Chữ ký xác thực giao dịch không hợp lệ.',
      invalid_amount: 'Số tiền giao dịch không khớp với giá trị đơn hàng.',
      '24': 'Khách hàng đã hủy giao dịch thanh toán trên cổng VNPay.',
      '51': 'Tài khoản không đủ số dư để thực hiện giao dịch.',
      '11': 'Đã hết thời gian chờ thanh toán (15 phút).',
      '13': 'Nhập sai mật khẩu OTP xác thực giao dịch.',
      '09': 'Thẻ/Tài khoản chưa đăng ký dịch vụ InternetBanking.',
      '75': 'Ngân hàng thanh toán đang bảo trì.',
      '99': 'Giao dịch thanh toán chưa hoàn tất hoặc có lỗi từ cổng thanh toán.'
    };

    if (!root) return;

    if (!code) {
      root.innerHTML =
        '<div class="confirmation-card">' +
          '<h2>Không tìm thấy thông tin giao dịch</h2>' +
          '<p class="muted" style="margin:0.75rem 0 1.5rem;">Vui lòng quay lại trang chủ hoặc tra cứu bằng mã đơn hàng.</p>' +
          '<a href="index.html" class="btn btn-primary">Quay về Trang chủ</a>' +
        '</div>';
      return;
    }

    let order = null;
    try {
      order = await API.trackOrder(code);
    } catch (_e) {
      order = null;
    }

    const isPaid = Boolean(order && order.payment_status === 'paid');

    if (isPaid) {
      Store.clearCart();
      root.innerHTML =
        '<div class="confirmation-card">' +
          '<div class="confirmation-card__icon">' + UI.ICONS.check + '</div>' +
          '<span class="eyebrow" style="justify-content:center;">Thanh toán VNPay thành công</span>' +
          '<h1 style="font-size:2.1rem;margin-top:0.65rem;">Đơn hàng đã được xác nhận thanh toán</h1>' +
          '<div class="confirmation-card__code">Mã đơn hàng: ' + Store.escapeHTML(code) + '</div>' +
          '<p class="muted" style="max-width:56ch;margin:0 auto 1.5rem;font-size:var(--text-sm);">Email xác nhận thanh toán và chi tiết đơn hàng đã được gửi tới hộp thư của bạn. Nếp Tre đã chuyển đơn sang bước kiểm tra chống ẩm mốc và đóng gói 3 lớp. Đơn giao thành công qua hạn đổi trả 7 ngày sẽ được trích 2% doanh thu vào Quỹ Đồng Hành Nếp Tre.</p>' +
          '<dl class="confirmation-details">' +
            '<div><dt>Mã giao dịch VNPay</dt><dd><strong>' + Store.escapeHTML(order.payment_ref || 'Đã xác thực HMAC-SHA512') + '</strong></dd></div>' +
            '<div><dt>Trạng thái đơn</dt><dd>' + Store.escapeHTML(order.status_label) + '</dd></div>' +
            '<div><dt>Người nhận</dt><dd>' + Store.escapeHTML(order.customer_name) + ' · ' + Store.escapeHTML(order.customer_phone_masked) + '</dd></div>' +
            '<div><dt>Tổng đã thanh toán</dt><dd class="price" style="font-weight:600;color:var(--accent-secondary);">' + Store.formatVND(order.totals.total) + '</dd></div>' +
          '</dl>' +
          '<div style="display:flex;flex-wrap:wrap;justify-content:center;gap:0.85rem;">' +
            '<a href="track.html?code=' + encodeURIComponent(code) + '" class="btn btn-accent">Theo dõi đơn hàng</a>' +
            '<a href="account.html" class="btn btn-secondary">Tài khoản của tôi</a>' +
            '<a href="index.html" class="btn btn-primary">Quay về Trang chủ</a>' +
          '</div>' +
        '</div>';
    } else {
      const canRetry = Boolean(order && order.can_retry_vnpay);
      const failureMsg = REASON_MESSAGES[reason] || 'Bạn đã hủy giao dịch hoặc thanh toán chưa được xác nhận. Đơn hàng vẫn được giữ để bạn thử thanh toán lại.';
      root.innerHTML =
        '<div class="confirmation-card" style="border-top-color:var(--status-error);">' +
          '<div class="confirmation-card__icon" style="background:var(--status-error-soft);color:var(--status-error);">✕</div>' +
          '<span class="eyebrow" style="justify-content:center;color:var(--status-error);">Thanh toán chưa hoàn tất</span>' +
          '<h1 style="font-size:2.1rem;margin-top:0.65rem;">Giao dịch VNPay chưa thành công</h1>' +
          '<div class="confirmation-card__code">Mã đơn hàng: ' + Store.escapeHTML(code) + '</div>' +
          '<p class="muted" style="max-width:52ch;margin:0 auto 1.5rem;font-size:var(--text-sm);">' + Store.escapeHTML(failureMsg) + '</p>' +
          '<div style="display:flex;flex-wrap:wrap;justify-content:center;gap:0.85rem;">' +
            (canRetry ? '<button type="button" class="btn btn-accent" id="retry-vnpay-btn">Thử thanh toán lại VNPay</button>' : '') +
            '<a href="track.html?code=' + encodeURIComponent(code) + '" class="btn btn-secondary">Xem trạng thái đơn</a>' +
            '<a href="shop.html" class="btn btn-primary">Quay lại cửa hàng</a>' +
          '</div>' +
        '</div>';

      const retryBtn = document.getElementById('retry-vnpay-btn');
      if (retryBtn) {
        retryBtn.addEventListener('click', async function () {
          retryBtn.disabled = true;
          retryBtn.textContent = 'Đang tạo liên kết VNPay mới...';
          try {
            const res = await API.retryVnpay(code);
            window.location.href = res.payment_url;
          } catch (err) {
            UI.showToast((err && err.message) || 'Không thể thử lại thanh toán.', 'error');
            retryBtn.disabled = false;
            retryBtn.textContent = 'Thử thanh toán lại VNPay';
          }
        });
      }
    }
  });
})();
