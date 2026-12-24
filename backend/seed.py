"""Idempotent database seeder reading canonical storefront data from js/data.js."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from sqlalchemy.orm import Session

from backend.auth import hash_password
from backend.config import PROJECT_ROOT
from backend.models import Category, Order, Product, User, Voucher

PRODUCT_SPACES: dict[str, list[str]] = {
    "den-van-may": ["phong-khach", "ban-an", "nha-hang", "resort"],
    "den-anh-truc": ["ban-an", "phong-khach", "quan-tra", "resort"],
    "den-ken-sang": ["phong-ngu", "goc-doc-sach", "van-phong", "qua-tang"],
    "binh-luc-binh": ["phong-khach", "ban-an", "qua-tang", "tan-gia"],
    "tuong-dong-chay": ["phong-khach", "van-phong", "dai-sanh", "qua-tang", "khai-truong"],
    "binh-dong-giao": ["phong-khach", "hanh-lang", "resort", "tan-gia"],
    "khay-tinh-tam": ["phong-khach", "phong-tra", "qua-tang", "tan-gia", "van-phong"],
    "bat-hoang-hon": ["ban-an", "phong-khach", "qua-tang", "tan-gia"],
    "lot-ly-thai-my": ["ban-an", "phong-khach", "qua-tang", "quan-ca-phe"],
    "dia-nhat-nguyet": ["phong-khach", "phong-ngu", "tuong-trong", "resort", "tan-gia"],
    "tranh-song-lua": ["phong-khach", "van-phong", "tuong-trong", "dai-sanh", "khai-truong"],
    "don-phu-vinh": ["phong-khach", "phong-ngu", "ban-tra", "resort"],
    "gio-an-nhien": ["phong-khach", "phong-ngu", "qua-tang", "tan-gia"],
}


@lru_cache(maxsize=1)
def load_frontend_catalog() -> dict:
    """Parse window.TrucLam.DATA JSON object from js/data.js as single source of truth."""
    data_js = PROJECT_ROOT / "js" / "data.js"
    src = data_js.read_text(encoding="utf-8")
    match = re.search(r"window\.TrucLam\.DATA\s*=\s*(\{[\s\S]*\});", src)
    if not match:
        raise RuntimeError("Could not parse window.TrucLam.DATA from js/data.js")
    return json.loads(match.group(1))


def seed_database(db: Session) -> dict[str, int]:
    """Idempotently populate categories, 12 products, vouchers, demo user/orders, and sync canonical copy."""
    data = load_frontend_catalog()

    # 1. Categories (insert or refresh canonical Nếp Tre copy)
    for idx, cat in enumerate(data["CATEGORIES"]):
        existing_cat = db.get(Category, cat["slug"])
        if not existing_cat:
            db.add(
                Category(
                    slug=cat["slug"],
                    name=cat["name"],
                    short_name=cat["shortName"],
                    tagline=cat["tagline"],
                    image=cat["image"],
                    sort_order=idx,
                )
            )
        else:
            existing_cat.name = cat["name"]
            existing_cat.short_name = cat["shortName"]
            existing_cat.tagline = cat["tagline"]
            existing_cat.sort_order = idx

    # 2. Products (insert or refresh canonical Nếp Tre copy while preserving live stock/price/active flags)
    for prod in data["PRODUCTS"]:
        existing_prod = db.get(Product, prod["id"])
        if not existing_prod:
            db.add(
                Product(
                    id=prod["id"],
                    sku=prod["sku"],
                    name=prod["name"],
                    category_slug=prod["category"],
                    base_price=int(prod["price"]),
                    badge=prod.get("badge"),
                    is_featured=bool(prod.get("isFeatured", False)),
                    is_active=True,
                    stock=15,
                    rating=float(prod.get("rating", 4.9)),
                    review_count=int(prod.get("reviewCount", 12)),
                    short_desc=prod["shortDesc"],
                    story=prod["story"],
                    artisan=prod["artisan"],
                    village=prod["village"],
                    craft_hours=int(prod["craftHours"]),
                    material=prod["material"],
                    dimensions=prod["dimensions"],
                    weight=prod["weight"],
                    care=prod["care"],
                    image=prod["image"],
                    gallery_json=prod["gallery"],
                    finishes_json=prod["finishes"],
                    sizes_json=prod["sizes"],
                    spaces_json=PRODUCT_SPACES.get(prod["id"], ["phong-khach"]),
                )
            )
        else:
            existing_prod.name = prod["name"]
            existing_prod.short_desc = prod["shortDesc"]
            existing_prod.story = prod["story"]
            existing_prod.artisan = prod["artisan"]
            existing_prod.village = prod["village"]
            existing_prod.material = prod["material"]
            existing_prod.dimensions = prod["dimensions"]
            existing_prod.care = prod["care"]
            existing_prod.sizes_json = prod["sizes"]

    # 3. Vouchers
    for code, v in data["VOUCHERS"].items():
        code_upper = code.upper()
        if not db.get(Voucher, code_upper):
            db.add(
                Voucher(
                    code=code_upper,
                    type=v["type"],
                    value=int(v.get("value", 0)),
                    label=v["label"],
                    is_active=True,
                    used_count=0,
                )
            )

    # 4. Demo customer account (idempotent)
    demo_user = db.query(User).filter(User.email == "khachhang@truclam.vn").first()
    if not demo_user:
        demo_user = User(
            full_name="Lê Hoàng Anh",
            email="khachhang@truclam.vn",
            phone="0987321654",
            password_hash=hash_password("truclam123"),
            role="customer",
        )
        db.add(demo_user)
        db.flush()

    # 5. Demo orders (only seed if orders table is completely empty)
    if db.query(Order).count() == 0:
        now = datetime.now(timezone.utc)
        demo_orders = [
            Order(
                order_code="TL-2026-1001",
                customer_name="Trần Bảo Minh",
                customer_phone="0908682419",
                customer_email="minh.kts@mocanh.vn",
                city="TP. Hồ Chí Minh",
                address="48 Xuân Thủy, Phường Thảo Điền, TP. Thủ Đức",
                note="Giao giờ hành chính, gọi trước 30 phút",
                shipping_method="crate",
                payment_method="vnpay",
                payment_status="paid",
                payment_ref="VNP14289011",
                paid_at=now - timedelta(days=5),
                email_status="sent",
                email_sent_at=now - timedelta(days=5),
                voucher_code="TRUCLAM10",
                subtotal=4200000,
                discount=420000,
                standard_fee=0,
                crate_fee=120000,
                total=3900000,
                status="completed",
                items_json=[
                    {
                        "product_id": "den-van-may",
                        "name": 'Đèn Thả Trần Xoắn Ốc "Vân Mây"',
                        "sku": "TL-DEN-01",
                        "image": "assets/images/prod-den-van-may.jpg",
                        "size_label": "Tiêu chuẩn (Ø 68cm)",
                        "finish_id": "hun-mat-ong",
                        "finish_name": "Tre hun mật ong",
                        "unit_price": 4200000,
                        "qty": 1,
                    }
                ],
                created_at=now - timedelta(days=5),
                updated_at=now - timedelta(days=2),
            ),
            Order(
                order_code="TL-2026-1002",
                customer_name="Nguyễn Thảo Vy",
                customer_phone="0914556789",
                customer_email="vy.nguyen@annhienresort.vn",
                city="Quảng Nam (Hội An)",
                address="126 Cửa Đại, Cẩm Châu, TP. Hội An",
                note="Đóng kiện gỗ kỹ cho đĩa tường",
                shipping_method="crate",
                payment_method="bank",
                payment_status="paid",
                payment_ref="VIETQR-CONFIRMED",
                paid_at=now - timedelta(days=2),
                email_status="sent",
                email_sent_at=now - timedelta(days=2),
                voucher_code=None,
                subtotal=6150000,
                discount=0,
                standard_fee=0,
                crate_fee=120000,
                total=6270000,
                status="shipping",
                items_json=[
                    {
                        "product_id": "dia-nhat-nguyet",
                        "name": 'Bộ 5 Đĩa Tre Đan Tường "Nhật Nguyệt"',
                        "sku": "TL-TRH-01",
                        "image": "assets/images/prod-dia-nhat-nguyet.jpg",
                        "size_label": "Bộ 5 đĩa (Phủ mảng 1.5m)",
                        "finish_id": "hun-mat-ong",
                        "finish_name": "Tre hun mật ong",
                        "unit_price": 2950000,
                        "qty": 1,
                    },
                    {
                        "product_id": "don-phu-vinh",
                        "name": 'Đôn Ngồi Đan Mắt Cáo "Phú Vinh"',
                        "sku": "TL-NOI-01",
                        "image": "assets/images/prod-don-phu-vinh.jpg",
                        "size_label": "Đôn tiêu chuẩn (C 45cm)",
                        "finish_id": "hun-mat-ong",
                        "finish_name": "Tre hun mật ong",
                        "unit_price": 3200000,
                        "qty": 1,
                    },
                ],
                created_at=now - timedelta(days=2),
                updated_at=now - timedelta(hours=8),
            ),
            Order(
                order_code="TL-2026-1003",
                user_id=demo_user.id,
                customer_name="Lê Hoàng Anh",
                customer_phone="0987321654",
                customer_email="khachhang@truclam.vn",
                city="Hà Nội",
                address="24 Quảng An, Quận Tây Hồ",
                note="Quà tặng tân gia, nhờ kèm thiệp chúc mừng",
                shipping_method="standard",
                payment_method="cod",
                payment_status="unpaid",
                email_status="sent",
                email_sent_at=now - timedelta(hours=6),
                voucher_code="FREESHIP",
                subtotal=1450000,
                discount=0,
                standard_fee=0,
                crate_fee=0,
                total=1450000,
                status="crafting",
                items_json=[
                    {
                        "product_id": "khay-tinh-tam",
                        "name": 'Khay Trà Tre Hun Ghép Đá "Tĩnh Tâm"',
                        "sku": "TL-TRA-01",
                        "image": "assets/images/prod-khay-tinh-tam.jpg",
                        "size_label": "Tiêu chuẩn (44 × 26cm)",
                        "finish_id": "hun-nau-tram",
                        "finish_name": "Tre hun nâu trầm",
                        "unit_price": 1450000,
                        "qty": 1,
                    }
                ],
                created_at=now - timedelta(hours=6),
                updated_at=now - timedelta(hours=2),
            ),
        ]
        db.add_all(demo_orders)

    db.commit()
    return {
        "categories": db.query(Category).count(),
        "products": db.query(Product).count(),
        "vouchers": db.query(Voucher).count(),
        "orders": db.query(Order).count(),
    }
