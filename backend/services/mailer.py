"""Real 0-VND Order Confirmation Email service (Brevo HTTPS API or Gmail SMTP SSL) with luxury HTML template."""
from __future__ import annotations

import html
import smtplib
from datetime import datetime, timedelta, timezone
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from backend.config import get_settings
from backend.database import SessionLocal
from backend.models import Order
from backend.services.vietqr import build_vietqr_info

try:
    VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
except Exception:
    VN_TZ = timezone(timedelta(hours=7))

VIETQR_DEADLINE_MINUTES = 60


def _to_vn_datetime(val: Any) -> datetime:
    if isinstance(val, datetime):
        dt = val
    elif isinstance(val, str) and val.strip():
        try:
            dt = datetime.fromisoformat(val.strip().replace("Z", "+00:00"))
        except ValueError:
            dt = datetime.now(timezone.utc)
    else:
        dt = datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(VN_TZ)


def format_vn_timestamp(dt: datetime) -> str:
    return dt.strftime("%H:%M:%S ngày %d/%m/%Y (GMT+7)")

PAYMENT_METHOD_LABELS = {
    "cod": "Thanh toán khi nhận hàng (COD)",
    "bank": "Chuyển khoản ngân hàng (VietQR)",
    "vnpay": "Thanh toán trực tuyến VNPay",
    "card": "Thẻ quốc tế",
}

PAYMENT_STATUS_LABELS = {
    "paid": "Đã thanh toán",
    "unpaid": "Chờ thanh toán",
    "verifying": "Chờ đối soát chuyển khoản",
    "pending_online": "Đang chờ thanh toán VNPay",
    "failed": "Thanh toán chưa hoàn tất",
    "refund_pending": "Chờ hoàn tiền",
    "refunded": "Đã hoàn tiền",
}

REFUND_STATUS_LABELS = {
    "none": "Không có",
    "pending": "Chờ hoàn tiền (đơn đã hủy)",
    "requested": "Đang xem xét hoàn tiền (7 ngày)",
    "refunded": "Đã hoàn tiền",
    "rejected": "Từ chối yêu cầu hoàn tiền",
}


def format_vnd(amount: int) -> str:
    return f"{max(0, int(amount)):,}".replace(",", ".") + "₫"


def is_email_configured() -> bool:
    s = get_settings()
    return bool((s.BREVO_API_KEY and s.MAIL_FROM_EMAIL) or (s.SMTP_USER and s.SMTP_PASSWORD))


def order_to_email_dict(order: Order) -> dict[str, Any]:
    return {
        "order_code": order.order_code,
        "customer_name": order.customer_name,
        "customer_phone": order.customer_phone,
        "customer_email": order.customer_email,
        "city": order.city,
        "address": order.address,
        "note": order.note,
        "shipping_method": order.shipping_method,
        "payment_method": order.payment_method,
        "payment_status": order.payment_status,
        "payment_ref": order.payment_ref,
        "voucher_code": order.voucher_code,
        "subtotal": order.subtotal,
        "discount": order.discount,
        "standard_fee": order.standard_fee,
        "crate_fee": order.crate_fee,
        "total": order.total,
        "cancel_reason": order.cancel_reason,
        "refund_status": order.refund_status,
        "refund_amount": order.refund_amount,
        "refund_reason": order.refund_reason,
        "refund_ref": order.refund_ref,
        "refund_note": order.refund_note,
        "created_at": order.created_at,
        "items": order.items_json or [],
    }


def render_order_email_html(
    order: dict[str, Any],
    public_base_url: str,
    event_type: str = "order_created",
    db=None,
) -> tuple[str, str, str]:
    """Build XSS-safe (subject, text_body, html_body) matching TRÚC LÂM Atelier gallery identity."""
    code = str(order["order_code"])
    esc = html.escape
    base = (public_base_url or "http://127.0.0.1:8000").rstrip("/")
    track_url = f"{base}/track.html?code={code}"

    pay_status = order.get("payment_status", "unpaid")
    pay_method = order.get("payment_method", "cod")
    pay_status_label = PAYMENT_STATUS_LABELS.get(pay_status, pay_status)
    pay_method_label = PAYMENT_METHOD_LABELS.get(pay_method, pay_method)

    if event_type == "order_cancelled":
        subject = f"[Nếp Tre] Xác nhận hủy đơn hàng {code}"
        headline = "Đơn hàng của bạn đã được hủy"
        badge_bg, badge_fg = "#F6E4E1", "#9C3B2B"
        intro_msg = f"Xin chào {esc(str(order['customer_name']))}, đơn hàng {esc(code)} đã được hủy theo yêu cầu. Lý do: {esc(str(order.get('cancel_reason') or 'Khách hàng yêu cầu hủy'))}."
    elif event_type == "refund_pending":
        subject = f"[Nếp Tre] Đã hủy đơn {code} và tiếp nhận hoàn tiền"
        headline = "Đơn hàng đã hủy và đang chờ hoàn tiền"
        badge_bg, badge_fg = "#F4E9D8", "#8C5A32"
        intro_msg = f"Xin chào {esc(str(order['customer_name']))}, đơn hàng {esc(code)} đã được hủy. Nếp Tre đã ghi nhận số tiền chờ hoàn {format_vnd(int(order.get('refund_amount') or order['total']))} và sẽ đối soát chuyển hoàn về tài khoản bạn cung cấp."
    elif event_type == "refund_requested":
        subject = f"[Nếp Tre] Đã tiếp nhận yêu cầu hoàn tiền đơn {code}"
        headline = "Đã tiếp nhận yêu cầu đổi trả và hoàn tiền"
        badge_bg, badge_fg = "#F4E9D8", "#8C5A32"
        intro_msg = f"Xin chào {esc(str(order['customer_name']))}, Nếp Tre đã tiếp nhận yêu cầu hoàn tiền trong 7 ngày cho đơn {esc(code)}. Lý do ghi nhận: {esc(str(order.get('refund_reason') or ''))}. Bộ phận chăm sóc khách hàng sẽ kiểm tra và phản hồi sớm."
    elif event_type == "refund_completed":
        subject = f"[Nếp Tre] Đã hoàn tiền đơn hàng {code}"
        headline = "Hoàn tiền thành công"
        badge_bg, badge_fg = "#E6EFE8", "#3B5242"
        ref_txt = f" Mã giao dịch đối soát: {esc(str(order.get('refund_ref') or 'Đã xác nhận'))}."
        note_txt = f" Ghi chú: {esc(str(order['refund_note']))}." if order.get("refund_note") else ""
        intro_msg = f"Xin chào {esc(str(order['customer_name']))}, Nếp Tre đã hoàn trả {format_vnd(int(order.get('refund_amount') or order['total']))} cho đơn hàng {esc(code)}.{ref_txt}{note_txt}"
    elif event_type == "refund_rejected":
        subject = f"[Nếp Tre] Phản hồi yêu cầu hoàn tiền đơn {code}"
        headline = "Cập nhật kết quả xử lý yêu cầu hoàn tiền"
        badge_bg, badge_fg = "#F6E4E1", "#9C3B2B"
        intro_msg = f"Xin chào {esc(str(order['customer_name']))}, yêu cầu hoàn tiền cho đơn {esc(code)} chưa được chấp thuận. Lý do từ bộ phận kiểm tra: {esc(str(order.get('refund_note') or 'Không đủ điều kiện hoàn trả'))}."
    elif event_type == "payment_confirmed" or pay_status == "paid":
        subject = f"[Nếp Tre] Thanh toán thành công đơn hàng {code}"
        headline = "Thanh toán đã được xác nhận"
        badge_bg, badge_fg = "#E6EFE8", "#3B5242"
        intro_msg = f"Xin chào {esc(str(order['customer_name']))}, Nếp Tre đã xác nhận thanh toán cho đơn hàng {esc(code)}. Đơn giao thành công qua hạn đổi trả 7 ngày sẽ được trích 2% doanh thu vào Quỹ Đồng Hành Nếp Tre gửi Hội Bảo trợ Người khuyết tật và Trẻ mồ côi TP. Hồ Chí Minh."
    else:
        subject = f"[Nếp Tre] Xác nhận đơn hàng {code}"
        headline = "Nếp Tre đã tiếp nhận đơn hàng của bạn"
        badge_bg, badge_fg = "#F4E9D8", "#8C5A32"
        intro_msg = f"Xin chào {esc(str(order['customer_name']))}, Nếp Tre đã ghi nhận đơn hàng {esc(code)}. Đơn giao thành công qua hạn đổi trả 7 ngày sẽ được trích 2% doanh thu vào Quỹ Đồng Hành Nếp Tre gửi Hội Bảo trợ Người khuyết tật và Trẻ mồ côi TP. Hồ Chí Minh."

    item_rows_html = []
    item_lines_txt = []
    for it in order.get("items") or []:
        name = str(it.get("name", ""))
        size_l = str(it.get("size_label", ""))
        fin_n = str(it.get("finish_name", ""))
        qty = int(it.get("qty", 1))
        line_total = int(it.get("unit_price", 0)) * qty
        item_lines_txt.append(f"- {name} ({size_l} / {fin_n}) x{qty}: {format_vnd(line_total)}")
        item_rows_html.append(
            f"<tr>"
            f"<td style='padding:10px 0;border-bottom:1px solid #E5DDD0;'>"
            f"<div style='font-weight:600;color:#1D1B18;'>{esc(name)}</div>"
            f"<div style='font-size:12px;color:#5C564D;'>{esc(size_l)} · {esc(fin_n)} × {qty}</div>"
            f"</td>"
            f"<td style='padding:10px 0;border-bottom:1px solid #E5DDD0;text-align:right;font-weight:500;white-space:nowrap;color:#1D1B18;'>"
            f"{format_vnd(line_total)}</td>"
            f"</tr>"
        )

    created_vn = _to_vn_datetime(order.get("created_at"))
    created_vn_str = format_vn_timestamp(created_vn)
    deadline_vn_str = ""
    if pay_method == "bank" and pay_status != "paid" and event_type == "order_created":
        deadline_vn_str = format_vn_timestamp(created_vn + timedelta(minutes=VIETQR_DEADLINE_MINUTES))

    # Embed dynamic VietQR block ONLY for unpaid bank transfer orders on active order events
    vietqr_html = ""
    if pay_method == "bank" and pay_status != "paid" and event_type in ("order_created", "payment_confirmed"):
        qr = build_vietqr_info(code, int(order["total"]), db=db)
        deadline_banner = (
            f"<div style='margin-top:12px;padding:10px 12px;background:#FFFDF9;border:1px solid #D5C9B6;border-radius:4px;font-size:12px;color:#9C3B2B;line-height:1.55;'>"
            f"Hạn chuyển khoản và giữ hàng: <strong>{esc(deadline_vn_str)}</strong><br/>"
            f"Sau 1 giờ nếu hệ thống chưa nhận được chuyển khoản, đơn hàng sẽ tự động hủy và hoàn lại tồn kho."
            f"</div>"
            if deadline_vn_str
            else ""
        )
        vietqr_html = (
            f"<div style='margin:22px 0;padding:18px;background:#EFE9DE;border-radius:4px;text-align:center;'>"
            f"<div style='font-size:12px;letter-spacing:1px;text-transform:uppercase;color:#8C5A32;font-weight:600;margin-bottom:8px;'>Chuyển khoản nhanh VietQR (NAPAS)</div>"
            f"<img src='{esc(qr['qr_url'])}' alt='Mã VietQR đơn {esc(code)}' width='210' style='max-width:210px;border-radius:4px;background:#FFFFFF;padding:6px;'/>"
            f"<div style='font-size:13px;color:#1D1B18;margin-top:10px;'>"
            f"Ngân hàng: <strong>{esc(qr['bank_id'])}</strong> · STK: <strong>{esc(qr['account_no'])}</strong><br/>"
            f"Chủ TK: <strong>{esc(qr['account_name'])}</strong><br/>"
            f"Nội dung: <strong>{esc(qr['transfer_content'])}</strong> · Số tiền: <strong>{format_vnd(qr['amount'])}</strong>"
            f"</div>{deadline_banner}</div>"
        )

    deadline_info_line = (
        f"<div style='color:#9C3B2B;'>Hạn thanh toán (tự hủy sau 1 giờ): <strong>{esc(deadline_vn_str)}</strong></div>"
        if deadline_vn_str
        else ""
    )

    ref_line = (
        f"<div>Mã giao dịch: <strong>{esc(str(order['payment_ref']))}</strong></div>"
        if order.get("payment_ref")
        else ""
    )
    discount_row = (
        f"<tr><td style='padding:4px 0;color:#3B5242;'>Ưu đãi ({esc(str(order.get('voucher_code') or ''))})</td>"
        f"<td style='padding:4px 0;text-align:right;color:#3B5242;'>−{format_vnd(int(order['discount']))}</td></tr>"
        if int(order.get("discount", 0)) > 0
        else ""
    )
    crate_row = (
        f"<tr><td style='padding:4px 0;color:#5C564D;'>Đóng gói gia cố bảo vệ</td>"
        f"<td style='padding:4px 0;text-align:right;'>{format_vnd(int(order['crate_fee']))}</td></tr>"
        if int(order.get("crate_fee", 0)) > 0
        else ""
    )
    std_ship_label = "Miễn phí" if int(order.get("standard_fee", 0)) == 0 else format_vnd(int(order["standard_fee"]))

    html_body = f"""<!DOCTYPE html>
<html lang="vi">
<body style="margin:0;padding:24px 12px;background:#F7F3EC;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;color:#1D1B18;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:620px;margin:0 auto;background:#FFFDF9;border:1px solid #E2D9CB;border-radius:4px;overflow:hidden;">
    <tr>
      <td style="background:#1D1B18;padding:24px 28px;text-align:center;">
        <div style="font-family:Georgia,'Times New Roman',serif;font-size:24px;letter-spacing:4px;color:#F7F3EC;font-weight:600;">NẾP TRE</div>
        <div style="font-size:10px;letter-spacing:2.5px;color:#D8B98A;text-transform:uppercase;margin-top:4px;">GIỮ NẾP VIỆT TRONG TỪNG SỢI ĐAN</div>
      </td>
    </tr>
    <tr>
      <td style="padding:28px;">
        <div style="display:inline-block;padding:4px 12px;border-radius:999px;background:{badge_bg};color:{badge_fg};font-size:12px;font-weight:600;margin-bottom:12px;">
          {esc(pay_status_label)}
        </div>
        <h1 style="margin:0 0 10px;font-family:Georgia,'Times New Roman',serif;font-size:24px;font-weight:500;color:#1D1B18;">{esc(headline)}</h1>
        <p style="margin:0 0 18px;font-size:14px;line-height:1.6;color:#5C564D;">
          {intro_msg}
        </p>

        <div style="background:#F7F3EC;padding:14px 16px;border-radius:4px;font-size:13px;line-height:1.65;margin-bottom:18px;">
          <div>Mã đơn hàng: <strong>{esc(code)}</strong></div>
          <div>Thời gian đặt hàng: <strong>{esc(created_vn_str)}</strong></div>
          {deadline_info_line}
          <div>Phương thức thanh toán: <strong>{esc(pay_method_label)}</strong></div>
          {ref_line}
          <div>Người nhận: <strong>{esc(str(order['customer_name']))}</strong> · {esc(str(order['customer_phone']))}</div>
          <div>Địa chỉ giao hàng: {esc(str(order['address']))}, {esc(str(order['city']))}</div>
        </div>

        {vietqr_html}

        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="font-size:14px;border-collapse:collapse;">
          {''.join(item_rows_html)}
        </table>

        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="font-size:13px;margin-top:14px;border-collapse:collapse;">
          <tr><td style="padding:4px 0;color:#5C564D;">Tạm tính</td><td style="padding:4px 0;text-align:right;">{format_vnd(int(order['subtotal']))}</td></tr>
          {discount_row}
          <tr><td style="padding:4px 0;color:#5C564D;">Vận chuyển tiêu chuẩn</td><td style="padding:4px 0;text-align:right;">{std_ship_label}</td></tr>
          {crate_row}
          <tr>
            <td style="padding:12px 0 0;border-top:1px solid #D5C9B6;font-size:16px;font-weight:600;color:#1D1B18;">Tổng thanh toán</td>
            <td style="padding:12px 0 0;border-top:1px solid #D5C9B6;text-align:right;font-size:16px;font-weight:600;color:#8C5A32;">{format_vnd(int(order['total']))}</td>
          </tr>
        </table>

        <div style="text-align:center;margin:26px 0 10px;">
          <a href="{esc(track_url)}" style="display:inline-block;padding:12px 26px;background:#8C5A32;color:#FFFDF9;text-decoration:none;font-size:14px;font-weight:500;border-radius:2px;">
            Tra cứu trạng thái đơn hàng
          </a>
        </div>
      </td>
    </tr>
    <tr>
      <td style="background:#EFE9DE;padding:16px 28px;text-align:center;font-size:12px;color:#5C564D;">
        Nếp Tre - Giữ nếp Việt trong từng sợi đan (TP. Hồ Chí Minh)<br/>
        Đóng gói 3 lớp chống ẩm và va đập · Đổi mới trong 7 ngày nếu hư hỏng vận chuyển
      </td>
    </tr>
  </table>
</body>
</html>"""

    deadline_txt_line = (
        f"Han chuyen khoan (tu huy sau 1 gio): {deadline_vn_str}\n"
        if deadline_vn_str
        else ""
    )
    text_body = (
        f"Nep Tre - {headline}\n"
        f"Ma don hang: {code}\n"
        f"Thoi gian dat hang: {created_vn_str}\n"
        f"{deadline_txt_line}"
        f"Trang thai thanh toan: {pay_status_label} ({pay_method_label})\n"
        f"Nguoi nhan: {order['customer_name']} - {order['customer_phone']}\n"
        f"Dia chi: {order['address']}, {order['city']}\n\n"
        "San pham:\n"
        + "\n".join(item_lines_txt)
        + f"\n\nTong thanh toan: {format_vnd(int(order['total']))}\n"
        f"Tra cuu don hang: {track_url}\n"
    )
    return subject, text_body, html_body


def send_order_email(
    order: dict[str, Any],
    public_base_url: str,
    event_type: str = "order_created",
    db=None,
) -> dict[str, Any]:
    """Send customer confirmation email via Brevo HTTPS API or Gmail SMTP SSL; never raises."""
    s = get_settings()
    to_email = str(order.get("customer_email") or "").strip()
    if not to_email:
        return {"status": "skipped", "provider": "none", "error": "Thiếu email người nhận."}

    subject, text_body, html_body = render_order_email_html(order, public_base_url, event_type=event_type, db=db)

    # 1. Brevo Transactional HTTPS API (0 VND, 300 emails/day, never blocked by Render SMTP ports)
    if s.BREVO_API_KEY and s.MAIL_FROM_EMAIL:
        try:
            payload = {
                "sender": {"name": s.MAIL_FROM_NAME, "email": s.MAIL_FROM_EMAIL},
                "to": [{"email": to_email, "name": str(order.get("customer_name") or to_email)}],
                "subject": subject,
                "htmlContent": html_body,
                "textContent": text_body,
            }
            with httpx.Client(timeout=httpx.Timeout(10.0, connect=4.0)) as client:
                resp = client.post(
                    "https://api.brevo.com/v3/smtp/email",
                    headers={"api-key": s.BREVO_API_KEY, "Content-Type": "application/json"},
                    json=payload,
                )
                resp.raise_for_status()
            return {"status": "sent", "provider": "brevo", "error": None}
        except Exception as exc:
            return {"status": "failed", "provider": "brevo", "error": str(exc)[:300]}

    # 2. Gmail / Custom SMTP SSL (port 465 with App Password)
    if s.SMTP_USER and s.SMTP_PASSWORD:
        try:
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            sender_email = s.MAIL_FROM_EMAIL or s.SMTP_USER
            msg["From"] = formataddr((str(Header(s.MAIL_FROM_NAME, "utf-8")), sender_email))
            msg["To"] = to_email
            msg.attach(MIMEText(text_body, "plain", "utf-8"))
            msg.attach(MIMEText(html_body, "html", "utf-8"))

            with smtplib.SMTP_SSL(s.SMTP_HOST, int(s.SMTP_PORT), timeout=10) as server:
                server.login(s.SMTP_USER, s.SMTP_PASSWORD)
                server.sendmail(sender_email, [to_email], msg.as_string())
            return {"status": "sent", "provider": "smtp", "error": None}
        except Exception as exc:
            return {"status": "failed", "provider": "smtp", "error": str(exc)[:300]}

    return {
        "status": "skipped",
        "provider": "none",
        "error": "Chưa cấu hình BREVO_API_KEY hoặc SMTP_USER/SMTP_PASSWORD trong biến môi trường.",
    }


def dispatch_order_email_task(
    order_code: str,
    public_base_url: str,
    event_type: str = "order_created",
    session_factory=None,
) -> dict[str, Any]:
    """Background task: load order, send email safely, and persist email_status in DB."""
    factory = session_factory or SessionLocal
    try:
        with factory() as db:
            order = db.get(Order, order_code)
            if not order:
                return {"status": "failed", "provider": "none", "error": "Order not found"}
            result = send_order_email(order_to_email_dict(order), public_base_url, event_type=event_type, db=db)
            order.email_status = result["status"]
            order.email_error = result["error"]
            if result["status"] == "sent":
                order.email_sent_at = datetime.now(timezone.utc)
            db.commit()
            return result
    except Exception as exc:
        return {"status": "failed", "provider": "none", "error": str(exc)[:300]}
