"""Vietnamese query constraint parser and Hybrid BM25 + Cosine RAG retriever."""
from __future__ import annotations

import math
import re
from typing import Any

from backend.rag.indexer import RAGChunk, RAGIndex, fetch_ollama_embedding, tokenize_vi
from backend.services.pricing import normalize_vi

# Accent-safe Vietnamese phrase patterns (word boundaries prevent false hits like "ch[o to]i", "bảo [quả]n", "đ[ơ]n hàng", "đ[ế]n")
CATEGORY_PATTERNS: dict[str, list[tuple[str, bool]]] = {
    # (pattern, require_accent_if_present) -> if original query has Vietnamese diacritics, check accented; otherwise check normalized
    "den-dieu-khac": [
        (r"\bđèn(?:\s+thả|\s+bàn|\s+trần|\s+ngủ|\s+tre|\s+mây)?\b", True),
        (r"\bden\s+(?:tha|ban|tran|ngu|tre|may)\b", False),
        (r"\bchieu\s+sang\b", False),
        (r"\bbong\s+do\b", False),
    ],
    "binh-tuong-tre": [
        (r"\bbình(?:\s+hoa|\s+tre|\s+cao)?\b", True),
        (r"\blọ\s+hoa\b", True),
        (r"\btượng\b", True),
        (r"\b(?:binh\s+hoa|lo\s+hoa|cam\s+hoa|tuong\s+tre|dieu\s+khac)\b", False),
    ],
    "khay-tra-ban-an": [
        (r"\b(?:khay\s+trà|bàn\s+trà|uống\s+trà|bát\s+tre|đĩa\s+ăn|sơn\s+mài)\b", True),
        (r"\b(?:khay\s+tra|ban\s+tra|uong\s+tra|bat\s+tre|dia\s+an|son\s+mai)\b", False),
    ],
    "tranh-decor-tuong": [
        (r"\b(?:tranh|treo\s+tường|đĩa\s+tường|đĩa\s+tre\s+đan\s+tường|phù\s+điêu|ốp\s+tường)\b", True),
        (r"\b(?:tranh|treo\s+tuong|dia\s+tuong|phu\s+dieu|op\s+tuong)\b", False),
    ],
    "gio-don-noi-that": [
        (r"\b(?:đôn|ghế\s+đôn|giỏ|đựng\s+chăn|đựng\s+gối)\b", True),
        (r"\b(?:ghe\s+don|don\s+ngoi|don\s+tre|gio\s+tre|gio\s+dung)\b", False),
    ],
}

SPACE_PATTERNS: dict[str, list[tuple[str, bool]]] = {
    "phong-khach": [(r"\b(?:phong\s+khach|tiep\s+khach)\b", False)],
    "ban-an": [(r"\b(?:ban\s+an|phong\s+an)\b", False)],
    "phong-ngu": [(r"\b(?:phong\s+ngu|dau\s+giuong|doc\s+sach)\b", False)],
    "qua-tang": [
        (r"\b(?:quà|quà\s+tặng|tân\s+gia|khai\s+trương|tặng\s+sếp|biếu)\b", True),
        (r"\b(?:qua\s+tang|tan\s+gia|khai\s+truong|tang\s+sep)\b", False),
    ],
    "van-phong": [(r"\b(?:van\s+phong|lam\s+viec|dai\s+sanh)\b", False)],
    "resort": [(r"\b(?:resort|villa|khach\s+san|homestay|quan\s+tra|nha\s+hang)\b", False)],
    "tuong-trong": [(r"\b(?:tuong\s+trong|mang\s+tuong|treo\s+tuong)\b", False)],
}

OUT_OF_CATALOG_PATTERNS: list[str] = [
    r"\bsofa\b",
    r"\bghe\s+sofa\b",
    r"\btu\s+lanh\b",
    r"\btivi\b",
    r"\bmay\s+giat\b",
    r"\bgiuong\s+ngu\b",
    r"\btu\s+quan\s+ao\b",
    r"\bdien\s+thoai\b",
    r"\blaptop\b",
    r"\bo\s+to\b",
    r"\bxe\s+may\b",
]

GENUINE_DECOR_PATTERNS: list[tuple[str, bool]] = [
    (r"\b(?:tre|nứa|mây\s+tre|decor|thủ\s+công|mỹ\s+nghệ|bảo\s+quản|voucher|vận\s+chuyển|làng\s+nghề|trúc\s+lâm)\b", True),
    (r"\b(?:tre|nua|may\s+tre|decor|thu\s+cong|my\s+nghe|bao\s+quan|voucher|van\s+chuyen|lang\s+nghe|truc\s+lam)\b", False),
]


def _has_diacritics(text: str) -> bool:
    return text.lower() != normalize_vi(text)


def _match_patterns(raw_lower: str, norm: str, has_accents: bool, patterns: list[tuple[str, bool]]) -> bool:
    for pat, accented in patterns:
        if accented:
            if has_accents and re.search(pat, raw_lower):
                return True
        else:
            if re.search(pat, norm):
                return True
    return False


# Price token pattern matching: "1tr5", "1.5tr", "2 triệu rưỡi", "300k", "300.000đ", "300000 đồng"
PRICE_TOKEN = (
    r"(?:"
    r"(\d+)\s*(tr|trieu)\s*(\d)"  # e.g. 1tr5 -> 1,500,000
    r"|(\d+(?:[.,]\d+)?)\s*(tr|trieu)\s*ruoi"  # e.g. 1 trieu ruoi -> 1,500,000
    r"|(\d+(?:[.,]\d+)?)\s*(tr|trieu|k|nghin|ngan)\b"  # e.g. 2 trieu, 1.5tr, 300k
    r"|(\d{1,3}(?:\.\d{3})+|\d{5,9})\s*(?:d|dong|vnd)?\b"  # e.g. 300.000d, 1.500.000
    r")"
)


def _extract_price_value(m: re.Match, offset: int = 0) -> int:
    g = m.groups()
    if g[offset + 0] is not None:  # 1tr5
        return int(g[offset + 0]) * 1_000_000 + int(g[offset + 2]) * 100_000
    if g[offset + 3] is not None:  # 1 trieu ruoi
        return int(round((float(g[offset + 3].replace(",", ".")) + 0.5) * 1_000_000))
    if g[offset + 5] is not None:  # 2 trieu / 300k
        val = float(g[offset + 5].replace(",", "."))
        unit = g[offset + 6].lower()
        return int(round(val * (1_000_000 if unit in ("tr", "trieu") else 1_000)))
    if g[offset + 7] is not None:  # 300.000d / 300000
        return int(g[offset + 7].replace(".", ""))
    return 0


def parse_query_constraints(query: str) -> dict[str, Any]:
    """Extract structured Vietnamese price bounds, categories, and room/space intents accurately."""
    raw_lower = str(query or "").lower()
    norm = normalize_vi(query).replace("₫", "d")
    has_accents = _has_diacritics(raw_lower)

    min_price: int | None = None
    max_price: int | None = None

    # 1. Range: "tu 3 den 5 trieu" / "10 den 20 trieu" / "500k - 2tr"
    simple_range = re.search(
        r"(?:tu\s+)?(\d+(?:[.,]\d+)?)\s*(tr|trieu|k|nghin|ngan)?\s*(?:den|toi|-|~)\s*" + PRICE_TOKEN,
        norm,
    )
    if simple_range:
        n1_str, u1 = simple_range.group(1), simple_range.group(2)
        p2 = _extract_price_value(simple_range, offset=2)
        if u1:
            mult = 1_000_000 if u1 in ("tr", "trieu") else 1_000
            p1 = int(round(float(n1_str.replace(",", ".")) * mult))
        else:
            # Inherit scale from upper bound
            mult = 1_000_000 if p2 >= 1_000_000 else (1_000 if p2 >= 10_000 else 1)
            p1 = int(round(float(n1_str.replace(",", ".")) * mult))
        min_price, max_price = min(p1, p2), max(p1, p2)
    else:
        under_m = re.search(r"(?:duoi|<=|khong qua|toi da|it hon|thap hon)\s*" + PRICE_TOKEN, norm)
        over_m = re.search(r"(?:tren|>=|hon|toi thieu)\s*" + PRICE_TOKEN, norm)
        approx_m = re.search(r"(?:tam|khoang|ngan sach|gia)\s*" + PRICE_TOKEN, norm)

        if under_m:
            max_price = _extract_price_value(under_m)
        if over_m:
            min_price = _extract_price_value(over_m)
        if not under_m and not over_m and approx_m:
            mid = _extract_price_value(approx_m)
            min_price = max(0, int(mid * 0.65))
            max_price = int(mid * 1.25)

    cat_hints = [
        slug for slug, pats in CATEGORY_PATTERNS.items() if _match_patterns(raw_lower, norm, has_accents, pats)
    ]
    space_hints = [
        sp for sp, pats in SPACE_PATTERNS.items() if _match_patterns(raw_lower, norm, has_accents, pats)
    ]

    # Out-of-catalog detection: strictly word-boundary matched, NOT bypassed by generic words like "máy" or "quần"
    matched_ooc = any(re.search(pat, norm) for pat in OUT_OF_CATALOG_PATTERNS)
    has_bamboo_signal = bool(cat_hints) or _match_patterns(raw_lower, norm, has_accents, GENUINE_DECOR_PATTERNS)
    out_of_catalog = matched_ooc and not has_bamboo_signal

    return {
        "min_price": min_price,
        "max_price": max_price,
        "category_hints": cat_hints,
        "space_hints": space_hints,
        "out_of_catalog": out_of_catalog,
    }


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, dot / (norm_a * norm_b))


def _bm25_score(query_tokens: list[str], chunk: RAGChunk, index: RAGIndex, k1: float = 1.5, b: float = 0.75) -> float:
    if not query_tokens or chunk.length == 0:
        return 0.0
    score = 0.0
    for term in set(query_tokens):
        tf = chunk.term_freqs.get(term, 0)
        if tf == 0:
            continue
        idf = index.idf.get(term, 0.0)
        denom = tf + k1 * (1.0 - b + b * (chunk.length / index.avgdl))
        score += idf * ((tf * (k1 + 1.0)) / denom)
    return score


def _matches_budget(chunk: RAGChunk, min_price: int | None, max_price: int | None) -> bool:
    price = int(chunk.metadata.get("price", 0))
    max_variant_price = int(chunk.metadata.get("max_variant_price", price))
    if max_price is not None and price > max_price:
        return False
    if min_price is not None and max_variant_price < min_price:
        return False
    return True


def retrieve(
    query: str,
    index: RAGIndex,
    ollama_url: str | None = None,
    embed_model: str | None = None,
    query_vector: list[float] | None = None,
    on_embed_failure=None,
) -> dict[str, Any]:
    """Run Hybrid BM25 + optional Vector Cosine retrieval with strict budget & category honesty."""
    constraints = parse_query_constraints(query)
    q_tokens = tokenize_vi(query)

    q_vec = query_vector
    if q_vec is None and index.has_vectors and ollama_url and embed_model:
        q_vec = fetch_ollama_embedding(query, ollama_url, embed_model, timeout=2.5)
        if q_vec is None and callable(on_embed_failure):
            on_embed_failure()

    use_vectors = bool(index.has_vectors and q_vec)
    retrieval_mode = "hybrid_vector" if use_vectors else "lexical_structured"

    raw_bm25 = {ch.id: _bm25_score(q_tokens, ch, index) for ch in index.chunks}
    max_bm25 = max(raw_bm25.values(), default=0.0) or 1.0

    def score_chunk(ch: RAGChunk) -> float:
        lex_norm = raw_bm25[ch.id] / max_bm25
        if use_vectors and ch.vector:
            vec_sim = cosine_similarity(q_vec, ch.vector)
            base = 0.55 * vec_sim + 0.45 * lex_norm
        else:
            base = lex_norm

        bonus = 0.0
        if ch.kind == "product":
            if ch.metadata.get("category") in constraints["category_hints"]:
                bonus += 0.35
            prod_spaces = set(ch.metadata.get("spaces", []))
            if prod_spaces.intersection(constraints["space_hints"]):
                bonus += 0.25
            if ch.metadata.get("stock", 0) <= 0:
                bonus -= 0.15
        else:
            guide_tags = set(ch.metadata.get("tags", []))
            if "qua-tang" in constraints["space_hints"] and "qua-tang" in guide_tags:
                bonus += 0.35
            if "den-dieu-khac" in constraints["category_hints"] and "den" in guide_tags:
                bonus += 0.25
        return base + bonus

    # 1. Rank Guides (top 2 with score > 0.12)
    scored_guides = sorted(
        ((score_chunk(g), g) for g in index.guide_chunks),
        key=lambda x: x[0],
        reverse=True,
    )
    selected_guides = [
        {"id": g.metadata["guide_id"], "title": g.metadata["guide_title"], "content": g.content}
        for sc, g in scored_guides[:2]
        if sc > 0.12
    ]

    # 2. Rank Products with strict budget + category honesty (C1)
    selected_products: list[dict[str, Any]] = []
    if not constraints["out_of_catalog"]:
        eligible = [
            p
            for p in index.product_chunks
            if _matches_budget(p, constraints["min_price"], constraints["max_price"])
        ]
        # When user explicitly asked for a specific category (e.g. "đèn dưới 2 triệu"), restrict to that category!
        if constraints["category_hints"]:
            eligible = [p for p in eligible if p.metadata.get("category") in constraints["category_hints"]]

        scored_prods = sorted(
            ((score_chunk(p), p) for p in eligible),
            key=lambda x: (x[0], 1 if x[1].metadata["product"].get("isFeatured") else 0),
            reverse=True,
        )

        has_price_or_intent = bool(
            constraints["min_price"] is not None
            or constraints["max_price"] is not None
            or constraints["category_hints"]
            or constraints["space_hints"]
        )
        min_threshold = 0.0 if has_price_or_intent else 0.18
        for sc, p in scored_prods:
            if len(selected_products) >= 3:
                break
            if sc >= min_threshold or (use_vectors and sc >= 0.35):
                selected_products.append(p.metadata["product"])

    sources = [f"Sản phẩm: {p['name']}" for p in selected_products] + [
        f"Kiến thức: {g['title']}" for g in selected_guides
    ]

    return {
        "products": selected_products,
        "guides": selected_guides,
        "sources": sources,
        "constraints": constraints,
        "retrieval_mode": retrieval_mode,
        "catalog_stats": index.catalog_stats,
    }
