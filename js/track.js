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

    const BANK_OPTIONS_HTML =
      '<option value="VCB">Vietcombank (VCB)</option>' +
      '<option value="MB">MBBank (MB)</option>' +
      '<option value="TCB">Techcombank (TCB)</option>' +
      '<option value="ICB">VietinBank (ICB)</option>' +
      '<option value="BIDV">BIDV</option>' +
      '<option value="ACB">ACB</option>' +
      '<option value="VPB">VPBank (VPB)</option>' +
      '<option value="TPB">TPBank (TPB)</option>' +
      '<option value="VBA">Agribank (VBA)</option>' +
      '<option value="STB">Sacombank (STB)</option>' +
      '<option value="VIB">VIB</option>';

    const form = document.getElementById('track-form');
    const input = document.getElementById('track-code-input');
    const resultEl = document.getElementById('track-result');
    let currentOrder = null;
    let countdownIntervalId = null;

    function stopCountdown() {
      if (countdownIntervalId) {
        window.clearInterval(countdownIntervalId);
        countdownIntervalId = null;
      }
    }

    function formatDateVN(iso) {
      try {
        const d = new Date(iso);
        const hh = String(d.getHours()).padStart(2, '0');
        const mm = String(d.getMinutes()).padStart(2, '0');
        const ss = String(d.getSeconds()).padStart(2, '0');
        const dd = String(d.getDate()).padStart(2, '0');
        const mo = String(d.getMonth() + 1).padStart(2, '0');
        const yyyy = d.getFullYear();
        return hh + ':' + mm + ':' + ss + ' ngày ' + dd + '/' + mo + '/' + yyyy;
      } catch (_e) {
        return iso || '';
      }
    }

    function formatRemaining(ms) {
      const totalSec = Math.max(0, Math.floor(ms / 1000));
      const h = Math.floor(totalSec / 3600);
      const m = Math.floor((totalSec % 3600) / 60);
      const s = totalSec % 60;
      const pad = function (n) { return String(n).padStart(2, '0'); };
      return (h > 0 ? pad(h) + ':' : '') + pad(m) + ':' + pad(s);
    }

    function startCountdown(orderCode, expiresIso) {
      stopCountdown();
      if (!expiresIso) return;
      const targetMs = new Date(expiresIso).getTime();
      if (isNaN(targetMs)) return;

      function tick() {
        const clockEl = document.getElementById('track-countdown-clock');
        const noteEl = document.getElementById('track-countdown-note');
        if (!clockEl) {
          stopCountdown();
          return;
        }
        const rem = targetMs - Date.now();
        if (rem <= 0) {
          clockEl.textContent = '00:00';
          if (noteEl) noteEl.textContent = 'Đã hết thời gian chờ thanh toán, đang tự động hủy đơn và hoàn kho...';
          stopCountdown();
          window.setTimeout(function () {
            lookup(orderCode);
          }, 800);
          return;
        }
        clockEl.textContent = formatRemaining(rem);
      }

      tick();
      countdownIntervalId = window.setInterval(tick, 1000);
    }

    function renderBankFields(prefix) {
      return (
        '<div class="form-grid-2">' +
          '<div class="field">' +
            '<label class="field__label" for="' + prefix + '-bank">Ngân hàng nhận hoàn tiền <span>*</span></label>' +
            '<select id="' + prefix + '-bank" class="select">' + BANK_OPTIONS_HTML + '</select>' +
          '</div>' +
          '<div class="field">' +
            '<label class="field__label" for="' + prefix + '-acc-no">Số tài khoản <span>*</span></label>' +
            '<input type="text" id="' + prefix + '-acc-no" class="input" placeholder="Nhập số tài khoản nhận tiền" required>' +
          '</div>' +
        '</div>' +
        '<div class="field" style="margin-top:0.65rem;">' +
          '<label class="field__label" for="' + prefix + '-acc-name">Tên chủ tài khoản (viết hoa không dấu) <span>*</span></label>' +
          '<input type="text" id="' + prefix + '-acc-name" class="input" placeholder="NGUYEN VAN A" required>' +
        '</div>'
      );
    }

    function renderOrder(order) {
      if (!resultEl) return;
      stopCountdown();
      currentOrder = order;
      const isCancelled = order.status === 'cancelled';
      const currentIdx = STEPS.findIndex(function (s) { return s.key === order.status; });
      const loggedIn = Boolean(API.getUserToken());

      const timelineHTML = isCancelled
        ? '<div class="track-cancelled-banner">' +
            'Đơn hàng này đã bị hủy. Số lượng tồn kho đã được hoàn lại vào kho Nếp Tre.' +
            (order.cancel_reason ? ' Lý do: ' + Store.escapeHTML(order.cancel_reason) : '') +
          '</div>'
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

      let refundBannerHTML = '';
      if (order.refund_status && order.refund_status !== 'none') {
        const isDone = order.refund_status === 'refunded';
        const isRej = order.refund_status === 'rejected';
        const bg = isDone ? '#E6EFE8' : (isRej ? '#F6E4E1' : '#F4E9D8');
        const fg = isDone ? '#3B5242' : (isRej ? '#9C3B2B' : '#8C5A32');
        refundBannerHTML =
          '<div style="margin:0 0 1.25rem;padding:0.95rem 1.15rem;border-radius:var(--radius-xs);background:' + bg + ';color:' + fg + ';font-size:var(--text-sm);line-height:1.55;">' +
            '<div style="font-weight:600;margin-bottom:0.25rem;">Trạng thái hoàn tiền: ' + Store.escapeHTML(order.refund_status_label || order.refund_status) + '</div>' +
            (order.refund_amount > 0 ? '<div>Số tiền đối soát hoàn trả: ' + Store.formatVND(order.refund_amount) + '</div>' : '') +
            (order.refund_reason ? '<div>Lý do ghi nhận: ' + Store.escapeHTML(order.refund_reason) + '</div>' : '') +
            (order.refund_ref ? '<div>Mã giao dịch hoàn tiền: ' + Store.escapeHTML(order.refund_ref) + '</div>' : '') +
            (order.refund_note ? '<div>Phản hồi từ Nếp Tre: ' + Store.escapeHTML(order.refund_note) + '</div>' : '') +
          '</div>';
      }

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

      const payPillCls = (order.payment_status === 'paid' || order.payment_status === 'refunded')
        ? 'status-pill--completed'
        : (order.payment_status === 'failed' ? 'status-pill--cancelled' : 'status-pill--pending');

      const countdownHTML = (order.payment_expires_at && order.status === 'pending' && order.payment_status !== 'paid')
        ? '<div id="track-payment-countdown" style="margin:0 0 1.25rem;padding:1rem 1.2rem;border-radius:var(--radius-xs);background:#F4E9D8;border:1px solid rgba(140,90,50,0.35);display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:0.75rem;">' +
            '<div>' +
              '<div style="font-size:var(--text-xs);font-weight:600;letter-spacing:0.06em;text-transform:uppercase;color:var(--accent-primary);">Thời gian còn lại chờ thanh toán</div>' +
              '<div id="track-countdown-note" style="font-size:var(--text-xs);color:var(--ink-secondary);margin-top:0.2rem;">Đơn sẽ tự động hủy và hoàn kho lúc ' + Store.escapeHTML(formatDateVN(order.payment_expires_at)) + ' nếu chưa thanh toán.</div>' +
            '</div>' +
            '<div id="track-countdown-clock" class="price" style="font-size:1.5rem;font-weight:600;color:var(--status-error);background:#FFFDF9;padding:0.35rem 0.9rem;border-radius:var(--radius-xs);border:1px solid rgba(168,68,50,0.28);">--:--</div>' +
          '</div>'
        : '';

      const verifyingBannerHTML = (order.payment_method === 'bank' && order.payment_status === 'verifying' && order.status === 'pending')
        ? '<div style="margin:0 0 1.25rem;padding:0.95rem 1.15rem;border-radius:var(--radius-xs);background:#E6EFE8;border:1px solid rgba(59,82,66,0.28);color:#3B5242;font-size:var(--text-sm);line-height:1.55;">' +
            '<div style="font-weight:600;margin-bottom:0.2rem;">Đã ghi nhận bạn báo đã chuyển khoản VietQR</div>' +
            '<div>Đồng hồ tự hủy 1 giờ đã tạm dừng. Nếp Tre đang kiểm tra sao kê ngân hàng và sẽ gửi email xác nhận ngay khi tiền khớp.</div>' +
            (order.payment_ref ? '<div style="font-size:var(--text-xs);margin-top:0.25rem;">Mã tham chiếu ghi nhận: ' + Store.escapeHTML(order.payment_ref) + '</div>' : '') +
          '</div>'
        : '';

      const vietqrHTML = order.vietqr
        ? '<div style="margin:0 0 1.5rem;padding:1.15rem;background:var(--bg-surface);border-radius:var(--radius-xs);text-align:center;">' +
            '<div style="font-size:var(--text-xs);letter-spacing:0.08em;text-transform:uppercase;color:var(--accent-primary);font-weight:600;margin-bottom:0.6rem;">Mã VietQR thanh toán cho đơn này</div>' +
            '<img src="' + Store.escapeHTML(order.vietqr.qr_url) + '" alt="VietQR ' + Store.escapeHTML(order.order_code) + '" style="width:200px;margin:0 auto 0.65rem;background:#fff;padding:6px;border-radius:4px;">' +
            '<div style="font-size:var(--text-xs);color:var(--ink-secondary);">' + Store.escapeHTML(order.vietqr.bank_id) + ' · <strong>' + Store.escapeHTML(order.vietqr.account_no) + '</strong> · Nội dung: <strong>' + Store.escapeHTML(order.vietqr.transfer_content) + '</strong></div>' +
          '</div>'
        : '';

      const confirmTransferBtnHTML = order.can_confirm_transfer
        ? '<button type="button" class="btn btn-primary btn-sm" id="toggle-transfer-panel">Tôi đã chuyển khoản</button>'
        : '';
      const retryHTML = order.can_retry_vnpay
        ? '<button type="button" class="btn btn-accent btn-sm" id="track-retry-vnpay" data-code="' + Store.escapeHTML(order.order_code) + '">Thanh toán lại qua VNPay</button>'
        : '';
      const cancelBtnHTML = order.can_cancel
        ? '<button type="button" class="btn btn-secondary btn-sm" id="toggle-cancel-panel" style="color:var(--status-error);border-color:var(--status-error);">Hủy đơn hàng</button>'
        : '';
      const refundBtnHTML = order.can_request_refund
        ? '<button type="button" class="btn btn-secondary btn-sm" id="toggle-refund-panel">Yêu cầu hoàn tiền (7 ngày)</button>'
        : '';

      const actionBarHTML = (confirmTransferBtnHTML || retryHTML || cancelBtnHTML || refundBtnHTML)
        ? '<div style="display:flex;gap:0.65rem;justify-content:center;flex-wrap:wrap;margin-bottom:1.25rem;">' + confirmTransferBtnHTML + retryHTML + cancelBtnHTML + refundBtnHTML + '</div>'
        : '';

      const phoneFieldTransfer = loggedIn
        ? ''
        : '<div class="field"><label class="field__label" for="transfer-phone">Số điện thoại đặt hàng (xác minh chính chủ) <span>*</span></label><input type="tel" id="transfer-phone" class="input" placeholder="Nhập đúng số điện thoại khi đặt đơn" required></div>';

      const transferPanelHTML = order.can_confirm_transfer
        ? '<form id="track-transfer-form" style="display:none;margin-bottom:1.5rem;padding:1.25rem;background:var(--bg-surface);border-radius:var(--radius-xs);border:1px solid var(--border-subtle);">' +
            '<h3 style="font-size:1.2rem;margin-bottom:0.45rem;">Xác nhận đã chuyển khoản VietQR</h3>' +
            '<p class="muted" style="font-size:var(--text-xs);margin-bottom:0.9rem;">Chỉ bấm sau khi bạn đã hoàn tất chuyển khoản trên ứng dụng ngân hàng. Đơn sẽ tạm dừng đếm ngược 1 giờ để Nếp Tre đối soát sao kê.</p>' +
            '<div style="display:flex;flex-direction:column;gap:0.75rem;">' +
              phoneFieldTransfer +
              '<div class="field">' +
                '<label class="field__label" for="transfer-ref-input">Mã giao dịch ngân hàng (tùy chọn, giúp đối soát nhanh hơn)</label>' +
                '<input type="text" id="transfer-ref-input" class="input" maxlength="60" placeholder="Ví dụ: FT2635812345">' +
              '</div>' +
              '<div class="field__error" id="transfer-form-error"></div>' +
              '<div style="display:flex;gap:0.6rem;justify-content:flex-end;">' +
                '<button type="button" class="btn btn-secondary btn-sm" id="close-transfer-panel">Đóng</button>' +
                '<button type="submit" class="btn btn-primary btn-sm" id="submit-transfer-btn">Gửi xác nhận đã chuyển khoản</button>' +
              '</div>' +
            '</div>' +
          '</form>'
        : '';

      const phoneFieldCancel = loggedIn
        ? ''
        : '<div class="field"><label class="field__label" for="cancel-phone">Số điện thoại đặt hàng (xác minh chính chủ) <span>*</span></label><input type="tel" id="cancel-phone" class="input" placeholder="Nhập đúng số điện thoại khi đặt đơn" required></div>';
      const phoneFieldRefund = loggedIn
        ? ''
        : '<div class="field"><label class="field__label" for="refund-phone">Số điện thoại đặt hàng (xác minh chính chủ) <span>*</span></label><input type="tel" id="refund-phone" class="input" placeholder="Nhập đúng số điện thoại khi đặt đơn" required></div>';

      const cancelPanelHTML = order.can_cancel
        ? '<form id="track-cancel-form" style="display:none;margin-bottom:1.5rem;padding:1.25rem;background:var(--bg-surface);border-radius:var(--radius-xs);border:1px solid var(--border-subtle);">' +
            '<h3 style="font-size:1.2rem;margin-bottom:0.5rem;">Hủy đơn hàng ' + Store.escapeHTML(order.order_code) + '</h3>' +
            '<p class="muted" style="font-size:var(--text-xs);margin-bottom:0.9rem;">' +
              (order.payment_status === 'paid'
                ? 'Đơn hàng này đã thanh toán. Khi hủy, tồn kho được hoàn lại và Nếp Tre sẽ đối soát hoàn trả ' + Store.formatVND(order.totals.total) + ' về tài khoản ngân hàng bạn cung cấp bên dưới.'
                : 'Khi hủy đơn, số lượng sản phẩm sẽ được trả lại vào kho Nếp Tre và gửi email xác nhận hủy.') +
            '</p>' +
            '<div style="display:flex;flex-direction:column;gap:0.75rem;">' +
              phoneFieldCancel +
              '<div class="field">' +
                '<label class="field__label" for="cancel-reason-select">Lý do hủy đơn <span>*</span></label>' +
                '<select id="cancel-reason-select" class="select">' +
                  '<option value="Đổi ý, chưa có nhu cầu mua">Đổi ý, chưa có nhu cầu mua</option>' +
                  '<option value="Nhập nhầm địa chỉ hoặc thông tin nhận hàng">Nhập nhầm địa chỉ hoặc thông tin nhận hàng</option>' +
                  '<option value="Muốn đổi sang sản phẩm hoặc kích thước khác">Muốn đổi sang sản phẩm hoặc kích thước khác</option>' +
                  '<option value="Muốn thay đổi phương thức thanh toán">Muốn thay đổi phương thức thanh toán</option>' +
                  '<option value="Khác">Lý do khác</option>' +
                '</select>' +
              '</div>' +
              '<div class="field">' +
                '<label class="field__label" for="cancel-reason-detail">Ghi chú thêm (tùy chọn)</label>' +
                '<input type="text" id="cancel-reason-detail" class="input" placeholder="Ghi rõ lý do nếu cần">' +
              '</div>' +
              (order.payment_status === 'paid' ? renderBankFields('cancel') : '') +
              '<div class="field__error" id="cancel-form-error"></div>' +
              '<div style="display:flex;gap:0.6rem;justify-content:flex-end;">' +
                '<button type="button" class="btn btn-secondary btn-sm" id="close-cancel-panel">Đóng</button>' +
                '<button type="submit" class="btn btn-primary btn-sm" id="submit-cancel-btn" style="background:var(--status-error);border-color:var(--status-error);">Xác nhận hủy đơn</button>' +
              '</div>' +
            '</div>' +
          '</form>'
        : '';

      const refundPanelHTML = order.can_request_refund
        ? '<form id="track-refund-form" style="display:none;margin-bottom:1.5rem;padding:1.25rem;background:var(--bg-surface);border-radius:var(--radius-xs);border:1px solid var(--border-subtle);">' +
            '<h3 style="font-size:1.2rem;margin-bottom:0.5rem;">Yêu cầu đổi trả và hoàn tiền trong 7 ngày</h3>' +
            '<p class="muted" style="font-size:var(--text-xs);margin-bottom:0.9rem;">Áp dụng cho đơn hàng hoàn tất trong 7 ngày nếu sản phẩm hư hỏng khi vận chuyển, ẩm mốc hoặc lỗi kỹ thuật từ xưởng. Đơn yêu cầu hoàn tiền sẽ được loại khỏi kỳ trích Quỹ Đồng Hành 2% cho đến khi xử lý xong.</p>' +
            '<div style="display:flex;flex-direction:column;gap:0.75rem;">' +
              phoneFieldRefund +
              '<div class="field">' +
                '<label class="field__label" for="refund-reason-select">Nhóm vấn đề gặp phải <span>*</span></label>' +
                '<select id="refund-reason-select" class="select">' +
                  '<option value="Hư hỏng, móp méo hoặc gãy nan do vận chuyển">Hư hỏng, móp méo hoặc gãy nan do vận chuyển</option>' +
                  '<option value="Sản phẩm bị ẩm mốc hoặc lỗi kỹ thuật từ xưởng">Sản phẩm bị ẩm mốc hoặc lỗi kỹ thuật từ xưởng</option>' +
                  '<option value="Giao sai mẫu, sai màu hoặc thiếu số lượng">Giao sai mẫu, sai màu hoặc thiếu số lượng</option>' +
                '</select>' +
              '</div>' +
              '<div class="field">' +
                '<label class="field__label" for="refund-reason-detail">Mô tả chi tiết tình trạng hàng <span>*</span></label>' +
                '<textarea id="refund-reason-detail" class="textarea" rows="2" placeholder="Mô tả vị trí hư hỏng hoặc lỗi sản phẩm để Nếp Tre kiểm tra đối soát" required></textarea>' +
              '</div>' +
              renderBankFields('refund') +
              '<div class="field__error" id="refund-form-error"></div>' +
              '<div style="display:flex;gap:0.6rem;justify-content:flex-end;">' +
                '<button type="button" class="btn btn-secondary btn-sm" id="close-refund-panel">Đóng</button>' +
                '<button type="submit" class="btn btn-accent btn-sm" id="submit-refund-btn">Gửi yêu cầu hoàn tiền</button>' +
              '</div>' +
            '</div>' +
          '</form>'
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
          countdownHTML +
          verifyingBannerHTML +
          refundBannerHTML +
          vietqrHTML +
          actionBarHTML +
          transferPanelHTML +
          cancelPanelHTML +
          refundPanelHTML +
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
              ? '<div class="summary-row summary-row--discount"><span>Ưu đãi (' + Store.escapeHTML(order.voucher_code || '') + ')</span><span class="price">-' + Store.formatVND(order.totals.discount) + '</span></div>'
              : '') +
            '<div class="summary-row"><span>Vận chuyển tiêu chuẩn</span><span class="price">' + (order.totals.standard_fee === 0 ? 'Miễn phí' : Store.formatVND(order.totals.standard_fee)) + '</span></div>' +
            (order.totals.crate_fee > 0
              ? '<div class="summary-row"><span>Đóng gói gia cố bảo vệ</span><span class="price">' + Store.formatVND(order.totals.crate_fee) + '</span></div>'
              : '') +
            '<div class="summary-row summary-row--total"><span>Tổng thanh toán</span><span class="price">' + Store.formatVND(order.totals.total) + '</span></div>' +
          '</div>' +
        '</article>';

      if (order.payment_expires_at && order.status === 'pending' && order.payment_status !== 'paid') {
        startCountdown(order.order_code, order.payment_expires_at);
      }
    }

    function renderError(message) {
      stopCountdown();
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
        return;
      }
      if (e.target.closest('#toggle-transfer-panel')) {
        const el = document.getElementById('track-transfer-form');
        if (el) el.style.display = el.style.display === 'none' ? 'block' : 'none';
        return;
      }
      if (e.target.closest('#close-transfer-panel')) {
        const el = document.getElementById('track-transfer-form');
        if (el) el.style.display = 'none';
        return;
      }
      if (e.target.closest('#toggle-cancel-panel')) {
        const el = document.getElementById('track-cancel-form');
        if (el) el.style.display = el.style.display === 'none' ? 'block' : 'none';
        return;
      }
      if (e.target.closest('#close-cancel-panel')) {
        const el = document.getElementById('track-cancel-form');
        if (el) el.style.display = 'none';
        return;
      }
      if (e.target.closest('#toggle-refund-panel')) {
        const el = document.getElementById('track-refund-form');
        if (el) el.style.display = el.style.display === 'none' ? 'block' : 'none';
        return;
      }
      if (e.target.closest('#close-refund-panel')) {
        const el = document.getElementById('track-refund-form');
        if (el) el.style.display = 'none';
      }
    });

    document.addEventListener('submit', async function (e) {
      if (e.target && e.target.id === 'track-transfer-form' && currentOrder) {
        e.preventDefault();
        const errEl = document.getElementById('transfer-form-error');
        const btn = document.getElementById('submit-transfer-btn');
        if (errEl) errEl.textContent = '';

        const phoneInp = document.getElementById('transfer-phone');
        const refInp = document.getElementById('transfer-ref-input');
        if (btn) btn.disabled = true;
        try {
          await API.confirmTransfer(currentOrder.order_code, {
            customer_phone: phoneInp ? phoneInp.value.trim() : null,
            transfer_ref: refInp ? refInp.value.trim() : null
          });
          UI.showToast('Đã ghi nhận thông báo chuyển khoản. Đồng hồ tự hủy đã tạm dừng.', 'success');
          await lookup(currentOrder.order_code);
        } catch (err) {
          if (errEl) errEl.textContent = (err && err.message) || 'Không thể gửi xác nhận chuyển khoản.';
          if (btn) btn.disabled = false;
        }
        return;
      }

      if (e.target && e.target.id === 'track-cancel-form' && currentOrder) {
        e.preventDefault();
        const errEl = document.getElementById('cancel-form-error');
        const btn = document.getElementById('submit-cancel-btn');
        if (errEl) errEl.textContent = '';

        const sel = document.getElementById('cancel-reason-select');
        const det = document.getElementById('cancel-reason-detail');
        const reasonText = (det && det.value.trim()) ? (sel.value + ': ' + det.value.trim()) : (sel ? sel.value : 'Khách yêu cầu hủy');
        const phoneInp = document.getElementById('cancel-phone');

        const payload = {
          reason: reasonText,
          customer_phone: phoneInp ? phoneInp.value.trim() : null
        };
        if (currentOrder.payment_status === 'paid') {
          payload.refund_bank_info = {
            bank_id: document.getElementById('cancel-bank').value,
            account_no: document.getElementById('cancel-acc-no').value.trim(),
            account_name: document.getElementById('cancel-acc-name').value.trim()
          };
        }
        if (btn) btn.disabled = true;
        try {
          await API.cancelOrder(currentOrder.order_code, payload);
          UI.showToast('Đã hủy đơn hàng ' + currentOrder.order_code + '.', 'success');
          await lookup(currentOrder.order_code);
        } catch (err) {
          if (errEl) errEl.textContent = (err && err.message) || 'Không thể hủy đơn hàng.';
          if (btn) btn.disabled = false;
        }
        return;
      }

      if (e.target && e.target.id === 'track-refund-form' && currentOrder) {
        e.preventDefault();
        const errEl = document.getElementById('refund-form-error');
        const btn = document.getElementById('submit-refund-btn');
        if (errEl) errEl.textContent = '';

        const sel = document.getElementById('refund-reason-select');
        const det = document.getElementById('refund-reason-detail');
        const phoneInp = document.getElementById('refund-phone');
        const payload = {
          reason: (sel ? sel.value + ': ' : '') + (det ? det.value.trim() : ''),
          customer_phone: phoneInp ? phoneInp.value.trim() : null,
          refund_bank_info: {
            bank_id: document.getElementById('refund-bank').value,
            account_no: document.getElementById('refund-acc-no').value.trim(),
            account_name: document.getElementById('refund-acc-name').value.trim()
          }
        };
        if (btn) btn.disabled = true;
        try {
          await API.requestRefund(currentOrder.order_code, payload);
          UI.showToast('Đã gửi yêu cầu hoàn tiền cho đơn ' + currentOrder.order_code + '.', 'success');
          await lookup(currentOrder.order_code);
        } catch (err) {
          if (errEl) errEl.textContent = (err && err.message) || 'Không thể gửi yêu cầu hoàn tiền.';
          if (btn) btn.disabled = false;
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
