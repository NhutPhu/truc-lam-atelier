(function () {
  document.addEventListener('DOMContentLoaded', async function () {
    if (window.TrucLam.API) {
      await window.TrucLam.API.loadCatalog();
    }
    const Store = window.TrucLam.Store;
    const UI = window.TrucLam.UI;
    const API = window.TrucLam.API;

    UI.init('account');

    const guestEl = document.getElementById('auth-guest-section');
    const memberEl = document.getElementById('auth-member-section');
    const loginForm = document.getElementById('login-form');
    const registerForm = document.getElementById('register-form');
    const loginErr = document.getElementById('login-error');
    const regErr = document.getElementById('register-error');
    const ordersListEl = document.getElementById('my-orders-list');
    const profileForm = document.getElementById('profile-form');

    // Switch Login / Register tabs
    document.querySelectorAll('[data-auth-tab]').forEach(function (tab) {
      tab.addEventListener('click', function () {
        const mode = tab.getAttribute('data-auth-tab');
        document.querySelectorAll('[data-auth-tab]').forEach(function (t) {
          t.classList.toggle('is-active', t === tab);
        });
        if (loginForm) loginForm.style.display = mode === 'login' ? 'flex' : 'none';
        if (registerForm) registerForm.style.display = mode === 'register' ? 'flex' : 'none';
      });
    });

    function payBadgeClass(status) {
      if (status === 'paid' || status === 'refunded') return 'status-pill--completed';
      if (status === 'failed') return 'status-pill--cancelled';
      return 'status-pill--pending';
    }

    async function renderMemberDashboard() {
      try {
        const [me, myOrdersRes] = await Promise.all([API.getMe(), API.getMyOrders()]);
        API.setUserSession(API.getUserToken(), me);
        const accLink = document.getElementById('header-account-link');
        if (accLink) {
          accLink.setAttribute('aria-label', 'Tài khoản của tôi (đã đăng nhập)');
          accLink.setAttribute('title', 'Tài khoản của tôi');
          if (!accLink.querySelector('.icon-badge')) {
            accLink.insertAdjacentHTML('beforeend', '<span class="icon-badge" style="min-width:9px;width:9px;height:9px;padding:0;background:#3B5242;" aria-hidden="true"></span>');
          }
        }

        if (guestEl) guestEl.style.display = 'none';
        if (memberEl) memberEl.style.display = 'block';

        const greet = document.getElementById('member-greeting');
        const emailEl = document.getElementById('member-email');
        const nameInp = document.getElementById('prof-name');
        const phoneInp = document.getElementById('prof-phone');
        if (greet) greet.textContent = 'Xin chào, ' + me.full_name;
        if (emailEl) emailEl.textContent = me.email;
        if (nameInp) nameInp.value = me.full_name || '';
        if (phoneInp) phoneInp.value = me.phone || '';

        const orders = myOrdersRes.orders || [];
        if (ordersListEl) {
          if (!orders.length) {
            ordersListEl.innerHTML =
              '<div class="empty-state">' +
                '<p class="muted">Bạn chưa có đơn hàng nào tại Nếp Tre.</p>' +
                '<a href="shop.html" class="btn btn-primary btn-sm">Xem danh mục sản phẩm</a>' +
              '</div>';
          } else {
            ordersListEl.innerHTML = orders.map(function (o) {
              const canRetry = o.payment_method === 'vnpay' && (o.payment_status === 'failed' || o.payment_status === 'pending_online') && o.status !== 'cancelled';
              return (
                '<article class="chat-log-card">' +
                  '<div style="display:flex;justify-content:space-between;align-items:center;gap:0.75rem;flex-wrap:wrap;margin-bottom:0.55rem;">' +
                    '<div>' +
                      '<strong style="font-size:1.05rem;">' + Store.escapeHTML(o.order_code) + '</strong>' +
                      '<span class="muted" style="font-size:var(--text-xs);margin-left:0.5rem;">' + Store.escapeHTML(new Date(o.created_at).toLocaleDateString('vi-VN')) + '</span>' +
                    '</div>' +
                    '<div style="display:flex;gap:0.4rem;flex-wrap:wrap;">' +
                      '<span class="status-pill status-pill--' + Store.escapeHTML(o.status) + '">' + Store.escapeHTML(o.status_label) + '</span>' +
                      '<span class="status-pill ' + payBadgeClass(o.payment_status) + '">' + Store.escapeHTML(o.payment_status_label) + '</span>' +
                      (o.refund_status && o.refund_status !== 'none'
                        ? '<span class="status-pill ' + (o.refund_status === 'refunded' ? 'status-pill--completed' : (o.refund_status === 'rejected' ? 'status-pill--cancelled' : 'status-pill--pending')) + '">' + Store.escapeHTML(o.refund_status_label) + '</span>'
                        : '') +
                    '</div>' +
                  '</div>' +
                  '<div class="muted" style="font-size:var(--text-xs);margin-bottom:0.65rem;">' +
                    (o.items || []).map(function (it) { return Store.escapeHTML(it.name) + ' × ' + it.qty; }).join(' · ') +
                  '</div>' +
                  (o.refund_ref ? '<div class="muted" style="font-size:var(--text-xs);margin-bottom:0.45rem;">Mã giao dịch hoàn tiền: ' + Store.escapeHTML(o.refund_ref) + '</div>' : '') +
                  '<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.65rem;">' +
                    '<strong class="price" style="color:var(--accent-primary);">' + Store.formatVND(o.total) + '</strong>' +
                    '<div style="display:flex;gap:0.5rem;flex-wrap:wrap;">' +
                      (canRetry ? '<button type="button" class="btn btn-accent btn-sm js-retry-vnpay" data-code="' + Store.escapeHTML(o.order_code) + '">Thanh toán lại VNPay</button>' : '') +
                      (o.can_cancel ? '<a href="track.html?code=' + encodeURIComponent(o.order_code) + '" class="btn btn-secondary btn-sm" style="color:var(--status-error);border-color:var(--status-error);">Hủy đơn</a>' : '') +
                      (o.can_request_refund ? '<a href="track.html?code=' + encodeURIComponent(o.order_code) + '" class="btn btn-secondary btn-sm">Yêu cầu hoàn tiền</a>' : '') +
                      '<a href="track.html?code=' + encodeURIComponent(o.order_code) + '" class="btn btn-secondary btn-sm">Xem chi tiết</a>' +
                    '</div>' +
                  '</div>' +
                '</article>'
              );
            }).join('');
          }
        }
      } catch (_err) {
        API.setUserSession('', null);
        if (guestEl) guestEl.style.display = 'block';
        if (memberEl) memberEl.style.display = 'none';
      }
    }

    if (loginForm) {
      loginForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        if (loginErr) loginErr.textContent = '';
        try {
          const res = await API.loginUser({
            email: document.getElementById('login-email').value.trim(),
            password: document.getElementById('login-password').value
          });
          API.setUserSession(res.token, res.user);
          UI.showToast('Đăng nhập thành công!', 'success');
          await renderMemberDashboard();
        } catch (err) {
          if (loginErr) loginErr.textContent = (err && err.message) || 'Đăng nhập thất bại.';
        }
      });
    }

    if (registerForm) {
      registerForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        if (regErr) regErr.textContent = '';
        try {
          const res = await API.registerUser({
            full_name: document.getElementById('reg-name').value.trim(),
            email: document.getElementById('reg-email').value.trim(),
            phone: document.getElementById('reg-phone').value.trim(),
            password: document.getElementById('reg-password').value
          });
          API.setUserSession(res.token, res.user);
          UI.showToast('Đăng ký tài khoản Nếp Tre thành công.', 'success');
          await renderMemberDashboard();
        } catch (err) {
          if (regErr) regErr.textContent = (err && err.message) || 'Đăng ký thất bại.';
        }
      });
    }

    if (profileForm) {
      profileForm.addEventListener('submit', async function (e) {
        e.preventDefault();
        try {
          const updated = await API.updateMe({
            full_name: document.getElementById('prof-name').value.trim(),
            phone: document.getElementById('prof-phone').value.trim()
          });
          API.setUserSession(API.getUserToken(), updated);
          document.getElementById('member-greeting').textContent = 'Xin chào, ' + updated.full_name;
          UI.showToast('Đã cập nhật thông tin tài khoản!', 'success');
        } catch (err) {
          UI.showToast((err && err.message) || 'Lỗi cập nhật hồ sơ.', 'error');
        }
      });
    }

    const logoutBtn = document.getElementById('member-logout-btn');
    if (logoutBtn) {
      logoutBtn.addEventListener('click', function () {
        API.setUserSession('', null);
        UI.showToast('Đã đăng xuất tài khoản.', 'info');
        window.location.reload();
      });
    }

    document.addEventListener('click', async function (e) {
      const btn = e.target.closest('.js-retry-vnpay');
      if (!btn) return;
      btn.disabled = true;
      try {
        const res = await API.retryVnpay(btn.getAttribute('data-code'));
        window.location.href = res.payment_url;
      } catch (err) {
        UI.showToast((err && err.message) || 'Không thể tạo lại liên kết VNPay.', 'error');
        btn.disabled = false;
      }
    });

    if (API.getUserToken()) {
      await renderMemberDashboard();
    }
  });
})();
