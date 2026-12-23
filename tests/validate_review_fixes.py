#!/usr/bin/env python3
"""Regression tests for the 5 Important findings from final whole-branch code review."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(rel):
    with open(os.path.join(ROOT, rel), "r", encoding="utf-8") as f:
        return f.read()


def hex_to_lum(hex_str):
    h = hex_str.lstrip("#")
    rgb = [int(h[i:i+2], 16) / 255.0 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast_ratio(c1, c2):
    l1, l2 = sorted([hex_to_lum(c1), hex_to_lum(c2)], reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def main():
    failures = []

    # 1. WCAG AA contrast (>= 4.5:1) for --ink-muted on --bg-surface (#EFE9DE) & footer placeholder alpha >= 0.6
    tokens = read("css/tokens.css")
    layout = read("css/layout.css")
    m = re.search(r"--ink-muted:\s*(#[0-9a-fA-F]{6})", tokens)
    if not m:
        failures.append("Fix 1: --ink-muted hex token not found")
    else:
        ratio = contrast_ratio(m.group(1), "#EFE9DE")
        if ratio < 4.5:
            failures.append(f"Fix 1: --ink-muted ({m.group(1)}) contrast on #EFE9DE is {ratio:.2f}:1 (< 4.5:1 WCAG AA)")
    pm = re.search(r"\.footer-newsletter__input::placeholder\s*\{[^}]*rgba\(247,\s*243,\s*236,\s*([0-9.]+)\)", layout)
    if not pm or float(pm.group(1)) < 0.6:
        failures.append("Fix 1: .footer-newsletter__input::placeholder alpha must be >= 0.6 for WCAG AA")

    # 2. Mobile header compact layout rule at <= 480px
    if "@media (max-width: 480px)" not in layout or "grid-template-columns: auto 1fr auto" not in layout:
        failures.append("Fix 2: css/layout.css missing @media (max-width: 480px) compact .header-inner layout")

    # 3. Closed overlays/lightbox hidden from keyboard tab order (visibility: hidden + inert/focus restore)
    ui_js = read("js/ui.js")
    prod_js = read("js/product.js")
    pages_css = read("css/pages.css")
    if "visibility: hidden" not in layout or "visibility: hidden" not in pages_css:
        failures.append("Fix 3: closed drawers/search/lightbox must set visibility: hidden")
    if ".inert" not in ui_js or "lastFocusedTrigger" not in ui_js:
        failures.append("Fix 3: js/ui.js must manage inert state and restore focus to lastFocusedTrigger")
    if "lastFocusedTrigger" not in prod_js:
        failures.append("Fix 3: js/product.js must restore focus when closing lightbox")

    # 4. Product page wishlist button active styling + dynamic initial aria-label
    if ".btn-secondary.js-wishlist-toggle.is-active" not in layout:
        failures.append("Fix 4: css/layout.css missing .btn-secondary.js-wishlist-toggle.is-active style")
    if "wishActive ? 'Bỏ yêu thích' : 'Lưu vào yêu thích'" not in prod_js:
        failures.append("Fix 4: js/product.js must set dynamic initial aria-label from wishActive")

    # 5. ?tag= URL parameter support on shop.html
    shop_js = read("js/shop.js")
    if "params.get('tag')" not in shop_js or "filters.tag" not in shop_js:
        failures.append("Fix 5: js/shop.js must parse and filter by ?tag= URL parameter")

    if failures:
        for f in failures:
            print("FAIL:", f, file=sys.stderr)
        sys.exit(1)

    print("PASS: All 5 Important code review regression checks passed.")


if __name__ == "__main__":
    main()
