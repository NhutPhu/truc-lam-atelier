#!/usr/bin/env python3
"""Validate HTML pages, local script/CSS/image references, duplicate IDs, and zero fetch() constraint."""
import os
import re
import sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class PageChecker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.refs = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if "id" in attr_map:
            self.ids.append(attr_map["id"])
        if tag == "link" and attr_map.get("rel") == "stylesheet" and "href" in attr_map:
            self.refs.append(attr_map["href"])
        if tag in ("script", "img") and "src" in attr_map:
            self.refs.append(attr_map["src"])


def fail(msg):
    print(f"FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


def validate_page(filename, required_ids):
    path = os.path.join(ROOT, filename)
    if not os.path.isfile(path):
        fail(f"Missing HTML file: {filename}")
    with open(path, "r", encoding="utf-8") as f:
        html = f.read()

    parser = PageChecker()
    parser.feed(html)

    # Duplicate ID check
    seen = set()
    dups = set()
    for i in parser.ids:
        if i in seen:
            dups.add(i)
        seen.add(i)
    if dups:
        fail(f"{filename} has duplicate IDs: {dups}")

    for req_id in required_ids:
        if req_id not in seen:
            fail(f"{filename} missing required element id='{req_id}'")

    # Local asset/script/css existence check
    for ref in parser.refs:
        if ref.startswith("http://") or ref.startswith("https://") or ref.startswith("data:"):
            continue
        clean_ref = ref.split("?")[0].split("#")[0]
        full = os.path.join(ROOT, clean_ref)
        if not os.path.isfile(full):
            fail(f"{filename} references missing local file: {ref}")

    # Check linked local JS has no fetch(
    for ref in parser.refs:
        if ref.endswith(".js") and not ref.startswith("http"):
            with open(os.path.join(ROOT, ref), "r", encoding="utf-8") as jf:
                if "fetch(" in jf.read():
                    fail(f"{ref} contains forbidden fetch()")


def main():
    targets = sys.argv[1:] or ["index.html"]
    specs = {
        "index.html": ["site-header", "site-footer", "site-overlays", "bento-categories", "featured-grid", "lookbook-stage", "craft-story", "testimonials-grid"],
        "shop.html": ["site-header", "site-footer", "site-overlays", "shop-sidebar", "shop-grid", "shop-search", "shop-sort", "active-chips"],
        "product.html": ["site-header", "site-footer", "site-overlays", "product-detail-root", "product-lightbox", "related-grid"],
        "checkout.html": ["site-header", "site-footer", "site-overlays", "checkout-form", "checkout-summary", "order-confirmation", "checkout-empty"],
    }
    for t in targets:
        if t not in specs:
            fail(f"Unknown target page: {t}")
        validate_page(t, specs[t])
    print(f"PASS: Validated HTML structure & local assets for {', '.join(targets)}.")


if __name__ == "__main__":
    main()
