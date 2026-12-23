#!/usr/bin/env python3
"""Validate all 4 CSS design system files: presence, spec tokens, balanced braces, defined var() refs, reduced-motion."""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS_FILES = ["css/tokens.css", "css/base.css", "css/layout.css", "css/pages.css"]
REQUIRED_TOKENS = [
    ("#F7F3EC", "canvas color"),
    ("#EFE9DE", "surface color"),
    ("#FFFDF9", "card color"),
    ("#1D1B18", "primary ink"),
    ("#5C564D", "secondary ink"),
    ("#8C5A32", "primary accent"),
    ("#704523", "primary accent hover"),
    ("#3B5242", "secondary accent"),
    ("#A84432", "error status"),
    ("Cormorant Garamond", "display font"),
    ("Be Vietnam Pro", "body font"),
]


def fail(msg):
    print(f"FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


def main():
    contents = {}
    for rel in CSS_FILES:
        path = os.path.join(ROOT, rel)
        if not os.path.isfile(path):
            fail(f"Missing CSS file: {rel}")
        with open(path, "r", encoding="utf-8") as f:
            contents[rel] = f.read()

    # Check spec tokens in tokens.css
    tok = contents["css/tokens.css"]
    for val, label in REQUIRED_TOKENS:
        if val.lower() not in tok.lower():
            fail(f"css/tokens.css missing required {label} ({val})")

    # Check balanced braces and collect defined custom properties
    defined_vars = set()
    used_vars = set()
    for rel, css in contents.items():
        clean = re.sub(r"/\*[\s\S]*?\*/", "", css)
        opens = clean.count("{")
        closes = clean.count("}")
        if opens != closes:
            fail(f"{rel} has unbalanced braces: {{={opens}, }}={closes}")
        defined_vars.update(re.findall(r"(--[a-zA-Z0-9-]+)\s*:", clean))
        for m in re.finditer(r"var\(\s*(--[a-zA-Z0-9-]+)", clean):
            used_vars.add((rel, m.group(1)))

    missing_vars = [(rel, v) for (rel, v) in used_vars if v not in defined_vars]
    if missing_vars:
        fail(f"Undefined CSS variables referenced: {missing_vars[:8]}")

    if "prefers-reduced-motion" not in contents["css/base.css"]:
        fail("css/base.css must respect prefers-reduced-motion")
    if "tabular-nums" not in contents["css/base.css"]:
        fail("css/base.css must set tabular-nums for prices")

    print("PASS: All 4 CSS layers, spec tokens, variable refs, and accessibility rules validated.")


if __name__ == "__main__":
    main()
