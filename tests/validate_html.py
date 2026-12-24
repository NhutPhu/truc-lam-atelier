#!/usr/bin/env python3
"""Validate HTML pages, local script/CSS/image references, duplicate IDs, and API/offline script rules."""
import os
import sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ALLOWED_FETCH_SCRIPTS = {"js/api.js", "js/chatbot.js", "js/track.js", "js/admin.js", "js/account.js", "js/payment-result.js"}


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


def validate_page(filename, required_ids, required_refs):
    path = os.path.join(ROOT, filename)
    if not os.path.isfile(path):
        fail(f"Missing HTML file: {filename}")
    with open(path, "r", encoding="utf-8") as f:
        html = f.read()

    parser = PageChecker()
    parser.feed(html)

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

    clean_refs = set()
    for ref in parser.refs:
        if ref.startswith("http://") or ref.startswith("https://") or ref.startswith("data:"):
            continue
        clean_ref = ref.split("?")[0].split("#")[0]
        clean_refs.add(clean_ref)
        full = os.path.join(ROOT, clean_ref)
        if not os.path.isfile(full):
            fail(f"{filename} references missing local file: {ref}")

    for req_ref in required_refs:
        if req_ref not in clean_refs:
            fail(f"{filename} missing required asset/script: {req_ref}")

    for ref in clean_refs:
        if ref.endswith(".js") and ref not in ALLOWED_FETCH_SCRIPTS:
            with open(os.path.join(ROOT, ref), "r", encoding="utf-8") as jf:
                if "fetch(" in jf.read():
                    fail(f"{ref} contains forbidden fetch() (only HTTP API client modules may call fetch)")


def main():
    targets = sys.argv[1:] or ["index.html", "shop.html", "product.html", "checkout.html"]
    specs = {
        "index.html": (
            ["site-header", "site-footer", "site-overlays", "bento-categories", "featured-grid", "lookbook-stage", "craft-story", "testimonials-grid"],
            ["css/chatbot.css", "js/api.js", "js/chatbot.js"],
        ),
        "shop.html": (
            ["site-header", "site-footer", "site-overlays", "shop-sidebar", "shop-grid", "shop-search", "shop-sort", "active-chips"],
            ["css/chatbot.css", "js/api.js", "js/chatbot.js"],
        ),
        "product.html": (
            ["site-header", "site-footer", "site-overlays", "product-detail-root", "product-lightbox", "related-grid"],
            ["css/chatbot.css", "js/api.js", "js/chatbot.js"],
        ),
        "checkout.html": (
            ["site-header", "site-footer", "site-overlays", "checkout-form", "checkout-summary", "order-confirmation", "checkout-empty"],
            ["css/chatbot.css", "js/api.js", "js/chatbot.js"],
        ),
        "track.html": (
            ["site-header", "site-footer", "site-overlays", "track-form", "track-result"],
            ["css/chatbot.css", "js/api.js", "js/chatbot.js", "js/track.js"],
        ),
        "admin.html": (
            ["admin-login-section", "admin-dashboard", "admin-stats-grid", "admin-orders-tbody", "admin-products-tbody", "admin-chat-logs", "admin-ai-form"],
            ["css/chatbot.css", "js/api.js", "js/admin.js"],
        ),
        "account.html": (
            ["site-header", "site-footer", "site-overlays", "auth-guest-section", "auth-member-section", "login-form", "register-form"],
            ["css/chatbot.css", "js/api.js", "js/chatbot.js", "js/account.js"],
        ),
        "payment-result.html": (
            ["site-header", "site-footer", "site-overlays", "payment-result-root"],
            ["css/chatbot.css", "js/api.js", "js/chatbot.js", "js/payment-result.js"],
        ),
        "payment-sandbox.html": (
            ["sandbox-order-code", "sandbox-amount", "sandbox-pay-btn", "sandbox-cancel-btn"],
            ["css/chatbot.css", "js/api.js"],
        ),
        "policy.html": (
            ["site-header", "site-footer", "site-overlays", "policy-fund-stats", "policy-fund-tbody", "legal-entity", "return-policy", "privacy-policy"],
            ["css/chatbot.css", "js/api.js", "js/chatbot.js", "js/policy.js"],
        ),
    }
    for t in targets:
        if t not in specs:
            fail(f"Unknown target page: {t}")
        req_ids, req_refs = specs[t]
        validate_page(t, req_ids, req_refs)
    print(f"PASS: Validated HTML structure & local assets for {', '.join(targets)}.")


if __name__ == "__main__":
    main()
