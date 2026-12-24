#!/usr/bin/env python3
"""Validate catalog data integrity and presence of all 15 bespoke visual assets."""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_JS = os.path.join(ROOT, "js", "data.js")
IMG_DIR = os.path.join(ROOT, "assets", "images")

EXPECTED_IMAGES = [
    "hero-interior.jpg",
    "lookbook-living.jpg",
    "craft-artisan.jpg",
    "prod-den-van-may.jpg",
    "prod-den-anh-truc.jpg",
    "prod-den-ken-sang.jpg",
    "prod-binh-luc-binh.jpg",
    "prod-tuong-dong-chay.jpg",
    "prod-binh-dong-giao.jpg",
    "prod-khay-tinh-tam.jpg",
    "prod-bat-hoang-hon.jpg",
    "prod-dia-nhat-nguyet.jpg",
    "prod-tranh-song-lua.jpg",
    "prod-don-phu-vinh.jpg",
    "prod-gio-an-nhien.jpg",
    "prod-lot-ly-tre.jpg",
]

EXPECTED_CATEGORIES = {
    "den-dieu-khac",
    "binh-tuong-tre",
    "khay-tra-ban-an",
    "tranh-decor-tuong",
    "gio-don-noi-that",
}

EXPECTED_FINISHES = {
    "tu-nhien",
    "hun-mat-ong",
    "hun-nau-tram",
    "phoi-son-mai",
}


def fail(msg):
    print(f"FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


def main():
    # 1. Verify all 15 image files exist and are > 10KB
    missing_imgs = []
    small_imgs = []
    for img in EXPECTED_IMAGES:
        full = os.path.join(IMG_DIR, img)
        if not os.path.isfile(full):
            missing_imgs.append(img)
        elif os.path.getsize(full) < 10_000:
            small_imgs.append((img, os.path.getsize(full)))
    if missing_imgs:
        fail(f"Missing image files ({len(missing_imgs)}): {', '.join(missing_imgs)}")
    if small_imgs:
        fail(f"Image files too small (<10KB): {small_imgs}")

    # 2. Verify js/data.js exists and parse embedded DATA JSON block
    if not os.path.isfile(DATA_JS):
        fail("js/data.js does not exist")

    with open(DATA_JS, "r", encoding="utf-8") as f:
        src = f.read()

    match = re.search(r"window\.TrucLam\.DATA\s*=\s*(\{[\s\S]*\});", src)
    if not match:
        fail("Could not find `window.TrucLam.DATA = { ... };` JSON-compatible object in js/data.js")

    try:
        data = json.loads(match.group(1))
    except json.JSONDecodeError as e:
        fail(f"js/data.js DATA object must be valid JSON syntax: {e}")

    # 3. Validate categories
    cats = data.get("CATEGORIES", [])
    cat_slugs = {c["slug"] for c in cats}
    if cat_slugs != EXPECTED_CATEGORIES:
        fail(f"Categories mismatch: expected {EXPECTED_CATEGORIES}, got {cat_slugs}")
    for c in cats:
        img_path = os.path.join(ROOT, c["image"])
        if not os.path.isfile(img_path):
            fail(f"Category image missing: {c['image']}")

    # 4. Validate finishes
    finishes = data.get("FINISHES", [])
    finish_ids = {fn["id"] for fn in finishes}
    if finish_ids != EXPECTED_FINISHES:
        fail(f"Finishes mismatch: expected {EXPECTED_FINISHES}, got {finish_ids}")

    # 5. Validate 13 products
    products = data.get("PRODUCTS", [])
    if len(products) != 13:
        fail(f"Expected 13 products, got {len(products)}")

    seen_ids = set()
    seen_skus = set()
    seen_main_images = set()
    required_fields = [
        "id", "sku", "name", "category", "price", "isFeatured",
        "rating", "reviewCount", "shortDesc", "story", "artisan",
        "village", "craftHours", "material", "dimensions", "weight",
        "care", "image", "gallery", "finishes", "sizes",
    ]
    for p in products:
        for field in required_fields:
            if field not in p:
                fail(f"Product {p.get('id')} missing field '{field}'")
        if p["id"] in seen_ids:
            fail(f"Duplicate product id: {p['id']}")
        seen_ids.add(p["id"])
        if p["sku"] in seen_skus:
            fail(f"Duplicate product SKU: {p['sku']}")
        seen_skus.add(p["sku"])
        if p["category"] not in EXPECTED_CATEGORIES:
            fail(f"Product {p['id']} has invalid category: {p['category']}")
        if p["image"] in seen_main_images:
            fail(f"Duplicate main product image: {p['image']}")
        seen_main_images.add(p["image"])
        for rel in [p["image"], *p["gallery"]]:
            if not os.path.isfile(os.path.join(ROOT, rel)):
                fail(f"Product {p['id']} references missing image: {rel}")
        for fn_id in p["finishes"]:
            if fn_id not in EXPECTED_FINISHES:
                fail(f"Product {p['id']} has invalid finish: {fn_id}")
        if not p["sizes"] or p["sizes"][0]["priceDelta"] != 0:
            fail(f"Product {p['id']} must have at least one size with first priceDelta == 0")

    featured_count = sum(1 for p in products if p["isFeatured"])
    if featured_count != 8:
        fail(f"Expected 8 featured products, got {featured_count}")

    # 6. Validate Lookbook hotspots
    hotspots = data.get("LOOKBOOK_HOTSPOTS", [])
    if len(hotspots) != 4:
        fail(f"Expected 4 lookbook hotspots, got {len(hotspots)}")
    for h in hotspots:
        if h["productId"] not in seen_ids:
            fail(f"Hotspot {h['id']} references unknown productId: {h['productId']}")

    # 7. Validate Vouchers
    vouchers = data.get("VOUCHERS", {})
    if "TRUCLAM10" not in vouchers or "FREESHIP" not in vouchers:
        fail("Missing required vouchers TRUCLAM10 or FREESHIP")

    # 8. Validate Testimonials
    testimonials = data.get("TESTIMONIALS", [])
    if len(testimonials) < 3:
        fail(f"Expected at least 3 testimonials, got {len(testimonials)}")

    print("PASS: All 16 images and 13 catalog products validated.")


if __name__ == "__main__":
    main()
