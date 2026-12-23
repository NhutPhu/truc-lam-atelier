#!/usr/bin/env python3
"""Validate js/store.js and js/ui.js interfaces, safety guards, and zero fetch() constraint."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STORE_JS = os.path.join(ROOT, "js", "store.js")
UI_JS = os.path.join(ROOT, "js", "ui.js")

STORE_REQUIRED = [
    "formatVND",
    "escapeHTML",
    "getCart",
    "addToCart",
    "updateCartQty",
    "removeFromCart",
    "clearCart",
    "getCartCount",
    "getCartSubtotal",
    "getFreeshipProgress",
    "getWishlist",
    "toggleWishlist",
    "isWishlisted",
    "saveLastOrder",
    "getLastOrder",
    "subscribe",
    "2000000",
]

UI_REQUIRED = [
    "init",
    "renderProductCard",
    "openCart",
    "closeAllOverlays",
    "showToast",
    "Escape",
    "js-quick-add",
    "js-wishlist-toggle",
]


def fail(msg):
    print(f"FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


def main():
    for path, label in [(STORE_JS, "js/store.js"), (UI_JS, "js/ui.js")]:
        if not os.path.isfile(path):
            fail(f"Missing {label}")

    with open(STORE_JS, "r", encoding="utf-8") as f:
        store_src = f.read()
    with open(UI_JS, "r", encoding="utf-8") as f:
        ui_src = f.read()

    for token in STORE_REQUIRED:
        if token not in store_src:
            fail(f"js/store.js missing required symbol/value: {token}")
    if "try" not in store_src or "catch" not in store_src:
        fail("js/store.js must wrap localStorage access in try/catch for Review Focus #1")

    for token in UI_REQUIRED:
        if token not in ui_src:
            fail(f"js/ui.js missing required symbol/hook: {token}")
    if "fetch(" in store_src or "fetch(" in ui_src:
        fail("fetch() is forbidden in static frontend scripts (file:// compatibility)")

    print("PASS: Store and UI module interfaces & safety guards validated.")


if __name__ == "__main__":
    main()
