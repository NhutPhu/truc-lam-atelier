(function () {
  document.addEventListener('DOMContentLoaded', async function () {
    if (window.TrucLam.API) {
      await window.TrucLam.API.loadCatalog();
    }
    const DATA = window.TrucLam.DATA;
    const Store = window.TrucLam.Store;
    const UI = window.TrucLam.UI;
    const API = window.TrucLam.API;

    UI.init('checkout');

    const STANDARD_SHIPPING_FEE = 45000;
    const WOODEN_CRATE_FEE = 120000;

    let selectedShipping = 'standard';
    let selectedPayment = 'vnpay';
    let appliedVoucherCode = null;
    let orderCompleted = false;

    const emptyEl = document.getElementById('checkout-empty');
    const mainEl = document.getElementById('checkout-main');
    const confirmEl = document.getElementById('order-confirmation');
    const formEl = document.getElementById('checkout-form');
    const summaryItemsEl = document.getElementById('summary-items');
    const summaryTotalsEl = document.getElementById('summary-totals');
    const shipStdLabel = document.getElementById('ship-standard-label');
    const voucherInput = document.getElementById('voucher-input');
    const voucherApplyBtn = document.getElementById('apply-voucher-btn');
    const voucherFeedback = document.getElementById('voucher-feedback');
    const bankPanel = document.getElementById('panel-bank');
    const vnpayPanel = document.getElementById('panel-vnpay');

    // Prefill customer info if signed in
    if (API && API.getUserToken()) {
      const cached = API.getCachedUser();
      if (cached) {
        const nEl = document.getElementById('co-name');
        const pEl = document.getElementById('co-phone');
        const eEl = document.getElementById('co-email');
        if (nEl && !nEl.value && cached.full_name) nEl.value = cached.full_name;
        if (pEl && !pEl.value && cached.phone) pEl.value = cached.phone;
        if (eEl && !eEl.value && cached.email) eEl.value = cached.email;
      }
    }

    function computeTotals() {
      const subtotal = Store.getCartSubtotal();
      const voucher = appliedVoucherCode ? DATA.VOUCHERS[appliedVoucherCode] : null;

      let discount = 0;
      if (voucher && voucher.type === 'percent') {
        discount = Math.round((subtotal * voucher.value) / 100);
      }

      const qualifiesFreeStandard =
        subtotal >= Store.FREESHIP_THRESHOLD ||
        (voucher && voucher.type === 'freeship');

      const standardFee = qualifiesFreeStandard ? 0 : STANDARD_SHIPPING_FEE;
      const crateFee = selectedShipping === 'crate' ? WOODEN_CRATE_FEE : 0;
      const total = Math.max(0, subtotal - discount + standardFee + crateFee);

      return {
        subtotal: subtotal,
        discount: discount,
        standardFee: standardFee,
        crateFee: crateFee,
        total: total,
        qualifiesFreeStandard: qualifiesFreeStandard
      };
    }

    function renderCheckout() {
      if (orderCompleted) return;
      const items = Store.getCart();

      if (items.length === 0) {
        if (emptyEl) emptyEl.style.display = 'flex';
        if (mainEl) mainEl.style.display = 'none';
        return;
      }

      if (emptyEl) emptyEl.style.display = 'none';
      if (mainEl) mainEl.style.display = 'grid';

      if (summaryItemsEl) {
        summaryItemsEl.innerHTML = items.map(function (item) {
          return (
            '<div class="summary-item">' +
              '<img src="' + Store.escapeHTML(item.image) + '" alt="' + Store.escapeHTML(item.name) + '">' +
              '<div>' +
                '<div class="summary-item__name">' + Store.escapeHTML(item.name) + '</div>' +
                '<div class="summary-item__meta">' + Store.escapeHTML(item.sizeLabel) + ' · ' + Store.escapeHTML(item.finishName) + ' × ' + item.qty + '</div>' +
              '</div>' +
              '<div class="price" style="font-size:var(--text-sm);">' + Store.formatVND(item.unitPrice * item.qty) + '</div>' +
            '</div>'
          );
        }).join('');
      }

      const t = computeTotals();
      if (shipStdLabel) {
        shipStdLabel.textContent = t.qualifiesFreeStandard ? 'Miễn phí' : Store.formatVND(STANDARD_SHIPPING_FEE);
      }

      if (summaryTotalsEl) {
        summaryTotalsEl.innerHTML =
          '<div class="summary-row">' +
            '<span>Tạm tính (' + Store.getCartCount() + ' tác phẩm)</span>' +
            '<span class="price">' + Store.formatVND(t.subtotal) + '</span>' +
          '</div>' +
          (t.discount > 0
            ? '<div class="summary-row summary-row--discount">' +
                '<span>Ưu đãi (' + Store.escapeHTML(appliedVoucherCode) + ')</span>' +
                '<span class="price">−' + Store.formatVND(t.discount) + '</span>' +
              '</div>'
            : '') +
          '<div class="summary-row">' +
            '<span>Vận chuyển tiêu chuẩn</span>' +
            '<span class="price">' + (t.standardFee === 0 ? 'Miễn phí' : Store.formatVND(t.standardFee)) + '</span>' +
          '</div>' +
          (t.crateFee > 0
            ? '<div class="summary-row">' +
                '<span>Đóng kiện gỗ bảo vệ</span>' +
                '<span class="price">' + Store.formatVND(t.crateFee) + '</span>' +
              '</div>'
            : '') +
          '<div class="summary-row summary-row--total">' +
            '<span>Tổng thanh toán</span>' +
            '<span class="price" id="checkout-grand-total">' + Store.formatVND(t.total) + '</span>' +
          '</div>';
      }
    }

    function renderVoucherFeedback(message, isOk) {
      if (!voucherFeedback) return;
      voucherFeedback.className = 'voucher-feedback ' + (isOk ? 'voucher-feedback--ok' : 'voucher-feedback--err');
      if (isOk && appliedVoucherCode) {
        voucherFeedback.innerHTML =
          '<span>' + Store.escapeHTML(message) + '</span>' +
          '<button type="button" id="remove-voucher-btn" style="text-decoration:underline;color:var(--ink-muted);">Gỡ mã</button>';
      } else {
        voucherFeedback.textContent = message;
      }
    }

    async function applyVoucher(rawCode) {
      const code = String(rawCode || '').trim().toUpperCase();
      if (!code) {
        appliedVoucherCode = null;
        renderVoucherFeedback('Vui lòng nhập mã ưu đãi trước khi áp dụng.', false);
        renderCheckout();
        return;
      }

      if (API && API.isHTTP()) {
        try {
          const res = await API.validateVoucher({
            code: code,
            subtotal: Store.getCartSubtotal(),
            shipping_method: selectedShipping
          });
          if (!res.valid) {
            appliedVoucherCode = null;
            renderVoucherFeedback(res.message || ('Mã "' + code + '" không hợp lệ.'), false);
          } else {
            appliedVoucherCode = res.code;
            if (voucherInput) voucherInput.value = res.code;
            renderVoucherFeedback(res.message, true);
          }
          renderCheckout();
          return;
        } catch (_err) {
          // Fall back to local validation if backend unavailable
        }
      }

      const voucher = Object.prototype.hasOwnProperty.call(DATA.VOUCHERS, code) ? DATA.VOUCHERS[code] : null;
      if (!voucher) {
        appliedVoucherCode = null;
        renderVoucherFeedback('Mã "' + code + '" không hợp lệ hoặc đã hết hạn.', false);
        renderCheckout();
        return;
      }
      appliedVoucherCode = code;
      if (voucherInput) voucherInput.value = code;
      const extraNote = code === 'FREESHIP' && selectedShipping === 'crate'
        ? ' (Áp dụng cho phí vận chuyển tiêu chuẩn; phụ phí đóng kiện gỗ giữ nguyên)'
        : '';
      renderVoucherFeedback('Đã áp dụng ' + code + ': ' + voucher.label + extraNote, true);
      renderCheckout();
    }

    // Shipping & Payment Radio bindings
    document.querySelectorAll('input[name="shipping"]').forEach(function (radio) {
      radio.addEventListener('change', function () {
        selectedShipping = radio.value;
        if (appliedVoucherCode === 'FREESHIP') {
          applyVoucher('FREESHIP');
        } else {
          renderCheckout();
        }
      });
    });

    document.querySelectorAll('input[name="payment"]').forEach(function (radio) {
      if (radio.checked) selectedPayment = radio.value;
      radio.addEventListener('change', function () {
        selectedPayment = radio.value;
        if (bankPanel) bankPanel.classList.toggle('is-hidden', selectedPayment !== 'bank');
        if (vnpayPanel) vnpayPanel.classList.toggle('is-hidden', selectedPayment !== 'vnpay');
      });
    });

    // Voucher bindings
    if (voucherApplyBtn) {
      voucherApplyBtn.addEventListener('click', function () {
        applyVoucher(voucherInput ? voucherInput.value : '');
      });
    }

    document.addEventListener('click', function (e) {
      const codePill = e.target.closest('.js-fill-voucher');
      if (codePill) {
        applyVoucher(codePill.getAttribute('data-code'));
        return;
      }
      if (e.target.closest('#remove-voucher-btn')) {
        appliedVoucherCode = null;
        if (voucherInput) voucherInput.value = '';
        if (voucherFeedback) voucherFeedback.textContent = '';
        renderCheckout();
      }
    });

    // Form Validation Helpers
    function setFieldError(inputId, errId, msg) {
      const input = document.getElementById(inputId);
      const err = document.getElementById(errId);
      if (input) input.classList.toggle('is-invalid', Boolean(msg));
      if (err) err.textContent = msg || '';
      return !msg;
    }

    function validateForm() {
      const nameVal = (document.getElementById('co-name').value || '').trim();
      const phoneRaw = (document.getElementById('co-phone').value || '').replace(/[\s.-]/g, '');
      const emailVal = (document.getElementById('co-email').value || '').trim();
      const cityVal = (document.getElementById('co-city').value || '').trim();
      const addressVal = (document.getElementById('co-address').value || '').trim();

      const okName = setFieldError('co-name', 'err-name', nameVal.length < 2 ? 'Vui lòng nhập họ và tên người nhận.' : '');
      const vnPhoneRegex = /^(0|\+84)[35789][0-9]{8}$/;
      const okPhone = setFieldError('co-phone', 'err-phone', !vnPhoneRegex.test(phoneRaw) ? 'Số điện thoại Việt Nam chưa hợp lệ (VD: 0908123456).' : '');
      const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
      const okEmail = setFieldError('co-email', 'err-email', !emailRegex.test(emailVal) ? 'Vui lòng nhập địa chỉ email hợp lệ.' : '');
      const okCity = setFieldError('co-city', 'err-city', !cityVal ? 'Vui lòng chọn Tỉnh / Thành phố.' : '');
      const okAddr = setFieldError('co-address', 'err-address', addressVal.length < 6 ? 'Vui lòng nhập địa chỉ giao hàng chi tiết.' : '');

      const allValid = okName && okPhone && okEmail && okCity && okAddr;
      if (!allValid) {
        const firstInvalid = formEl.querySelector('.is-invalid');
        if (firstInvalid) firstInvalid.focus();
        return null;
      }

      return {
        name: nameVal,
        phone: phoneRaw,
        email: emailVal,
        city: cityVal,
        address: addressVal,
        note: (document.getElementById('co-note').value || '').trim()
      };
    }

    function renderConfirmation(order) {
      if (!confirmEl) return;
      const paymentLabels = {
        cod: 'Thanh toán khi nhận hàng (COD)',
        bank: 'Chuyển khoản ngân hàng (VietQR động)',
        vnpay: 'Thanh toán trực tuyến VNPay',
        card: 'Thẻ quốc tế'
      };
      const shippingLabels = {
        standard: 'Giao tiêu chuẩn, đóng gói 3 lớp',
        crate: 'Đóng gói gia cố bảo vệ'
      };

      const vietqrBlock = order.vietqr
        ? '<div style="margin:0 auto 1.5rem;padding:1.25rem;background:var(--bg-surface);border-radius:var(--radius-xs);max-width:420px;">' +
            '<div style="font-size:var(--text-xs);letter-spacing:0.1em;text-transform:uppercase;color:var(--accent-primary);font-weight:600;margin-bottom:0.65rem;">Quét mã VietQR để chuyển khoản nhanh</div>' +
            '<img src="' + Store.escapeHTML(order.vietqr.qr_url) + '" alt="Mã VietQR đơn ' + Store.escapeHTML(order.orderCode) + '" style="width:220px;margin:0 auto 0.75rem;border-radius:4px;background:#fff;padding:6px;">' +
            '<div style="font-size:var(--text-xs);color:var(--ink-secondary);line-height:1.6;">' +
              'Ngân hàng: <strong>' + Store.escapeHTML(order.vietqr.bank_id) + '</strong> · STK: <strong class="price">' + Store.escapeHTML(order.vietqr.account_no) + '</strong><br>' +
              'Chủ TK: <strong>' + Store.escapeHTML(order.vietqr.account_name) + '</strong><br>' +
              'Nội dung: <strong>' + Store.escapeHTML(order.vietqr.transfer_content) + '</strong> · Số tiền: <strong class="price">' + Store.formatVND(order.vietqr.amount) + '</strong>' +
            '</div>' +
          '</div>'
        : '';

      confirmEl.innerHTML =
        '<div class="confirmation-card__icon">' + UI.ICONS.check + '</div>' +
        '<span class="eyebrow" style="justify-content:center;">Đặt hàng thành công</span>' +
        '<h2 style="margin-top:0.65rem;">Cảm ơn ' + Store.escapeHTML(order.customer.name) + ' đã đặt hàng tại Nếp Tre</h2>' +
        '<div class="confirmation-card__code">Mã đơn hàng: ' + Store.escapeHTML(order.orderCode) + '</div>' +
        '<p class="muted" style="max-width:56ch;margin:0 auto 1.5rem;font-size:var(--text-sm);">Thông tin chi tiết đơn hàng đang được gửi tới email ' + Store.escapeHTML(order.customer.email) + '. Đơn giao thành công qua hạn đổi trả 7 ngày sẽ được trích 2% doanh thu vào Quỹ Đồng Hành Nếp Tre.</p>' +
        vietqrBlock +
        '<dl class="confirmation-details">' +
          '<div><dt>Người nhận</dt><dd>' + Store.escapeHTML(order.customer.name) + ' · ' + Store.escapeHTML(order.customer.phone) + '</dd></div>' +
          '<div><dt>Địa chỉ giao hàng</dt><dd>' + Store.escapeHTML(order.customer.address + ', ' + order.customer.city) + '</dd></div>' +
          '<div><dt>Vận chuyển</dt><dd>' + Store.escapeHTML(shippingLabels[order.shipping] || '') + '</dd></div>' +
          '<div><dt>Thanh toán</dt><dd>' + Store.escapeHTML(paymentLabels[order.payment] || '') + '</dd></div>' +
          '<div><dt>Số lượng sản phẩm</dt><dd>' + order.items.reduce(function (s, i) { return s + i.qty; }, 0) + ' sản phẩm</dd></div>' +
          '<div><dt>Tổng thanh toán</dt><dd class="price" style="font-weight:600;color:var(--accent-primary);">' + Store.formatVND(order.totals.total) + '</dd></div>' +
        '</dl>' +
        '<div style="display:flex;flex-wrap:wrap;justify-content:center;gap:0.85rem;">' +
          '<a href="track.html?code=' + encodeURIComponent(order.orderCode) + '" class="btn btn-accent">Tra cứu trạng thái đơn</a>' +
          '<a href="index.html" class="btn btn-primary">Quay về Trang chủ</a>' +
          '<a href="shop.html" class="btn btn-secondary">Xem thêm sản phẩm</a>' +
        '</div>';

      if (mainEl) mainEl.style.display = 'none';
      if (emptyEl) emptyEl.style.display = 'none';
      confirmEl.style.display = 'block';
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }

    if (formEl) {
      formEl.addEventListener('submit', async function (e) {
        e.preventDefault();
        const customer = validateForm();
        if (!customer) {
          UI.showToast('Vui lòng kiểm tra lại thông tin giao hàng còn thiếu.', 'error');
          return;
        }

        const submitBtn = document.getElementById('submit-order-btn');
        if (submitBtn) {
          submitBtn.disabled = true;
          submitBtn.textContent = 'Đang tạo đơn hàng...';
        }

        const cartItems = Store.getCart();
        let order = null;

        if (API && API.isHTTP()) {
          try {
            const apiRes = await API.createOrder({
              customer_name: customer.name,
              customer_phone: customer.phone,
              customer_email: customer.email,
              city: customer.city,
              address: customer.address,
              note: customer.note,
              shipping_method: selectedShipping,
              payment_method: selectedPayment,
              voucher_code: appliedVoucherCode,
              items: cartItems.map(function (it) {
                return {
                  product_id: it.productId,
                  size_label: it.sizeLabel,
                  finish_id: it.finishId,
                  qty: it.qty
                };
              })
            });
            order = {
              orderCode: apiRes.order_code,
              createdAt: apiRes.created_at,
              customer: apiRes.customer,
              shipping: apiRes.shipping_method,
              payment: apiRes.payment_method,
              paymentUrl: apiRes.payment_url,
              vietqr: apiRes.vietqr,
              voucher: apiRes.voucher_code,
              items: apiRes.items,
              totals: apiRes.totals
            };

            if (apiRes.payment_url) {
              orderCompleted = true;
              Store.saveLastOrder(order);
              Store.clearCart();
              window.location.href = apiRes.payment_url;
              return;
            }
          } catch (err) {
            UI.showToast((err && err.message) || 'Không thể kết nối máy chủ để tạo đơn hàng. Vui lòng thử lại.', 'error');
            if (submitBtn) {
              submitBtn.disabled = false;
              submitBtn.textContent = 'Hoàn tất đặt hàng';
            }
            return;
          }
        }

        if (!order && (!API || !API.isHTTP())) {
          const randNum = Math.floor(1000 + Math.random() * 9000);
          order = {
            orderCode: 'TL-2026-' + randNum,
            createdAt: new Date().toISOString(),
            customer: customer,
            shipping: selectedShipping,
            payment: selectedPayment,
            voucher: appliedVoucherCode,
            items: cartItems,
            totals: computeTotals()
          };
        }

        orderCompleted = true;
        Store.saveLastOrder(order);
        Store.clearCart();
        renderConfirmation(order);
        UI.showToast('Đặt hàng thành công! Mã đơn ' + order.orderCode, 'success');
      });
    }

    Store.subscribe(renderCheckout);
    renderCheckout();
  });
})();
