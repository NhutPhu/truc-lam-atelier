"""Vietnamese query constraint parser and Hybrid BM25 + Cosine RAG retriever."""
from __future__ import annotations

import math
import re
from typing import Any

from backend.rag.indexer import RAGChunk, RAGIndex, fetch_ollama_embedding, tokenize_vi
from backend.services.pricing import normalize_vi

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "den-dieu-khac": ["den", "den tha", "den ban", "den tran", "den ngu", "chieu sang", "bong do"],
    "binh-tuong-tre": ["binh", "lo hoa", "cam hoa", "tuong", "dieu khac", "de ban", "san"],
    "khay-tra-ban-an": ["khay tra", "ban tra", "uong tra", "bat", "dia an", "son mai", "ban an"],
    "tranh-decor-tuong": ["tranh", "treo tuong", "dia tuong", "tuong trong", "phu dieu", "op tuong"],
    "gio-don-noi-that": ["don", "ghe don", "gio", "dung chan", "dung goi", "dung do", "noi that"],
}

SPACE_KEYWORDS: dict[str, list[str]] = {
    "phong-khach": ["phong khach", "sofa", "tiep khach"],
    "ban-an": ["ban an", "phong an", "bep"],
    "phong-ngu": ["phong ngu", "dau giuong", "doc sach"],
    "qua-tang": ["qua", "tan gia", "khai truong", "tang sep", "doi tac", "bieu"],
    "van-phong": ["van phong", "lam viec", "cong ty", "dai sanh"],
    "resort": ["resort", "villa", "khach san", "homestay", "quan tra", "nha hang"],
    "tuong-trong": ["tuong trong", "mang tuong", "treo tuong"],
}

OUT_OF_CATALOG_TERMS = [
    "sofa", "tu lanh", "tivi", "may giat", "giuong ngu", "tu quan ao", "dien thoai", "laptop", "o to",
]


def _parse_number_vnd(num_str: str, unit: str) -> int:
    val = float(num_str.replace(",", "."))
    u = unit.strip().lower()
    if u in ("tr", "trieu", "m"):
        return int(round(val * 1_000_000))
    if u in ("k", "nghin", "ngan"):
        return int(round(val * 1_000))
    return int(round(val))


def parse_query_constraints(query: str) -> dict[str, Any]:
    """Extract structured Vietnamese price bounds, categories, and room/space intents."""
    norm = normalize_vi(query)
    min_price: int | None = None
    max_price: int | None = None

    # Range: "tu 2 den 4 trieu" / "2 - 4tr" / "2tr den 4tr"
    range_match = re.search(
        r"(?:tu\s+)?(\d+(?:[.,]\d+)?)\s*(tr|trieu|k|nghin|ngan)?\s*(?:den|toi|-|~)\s*(\d+(?:[.,]\d+)?)\s*(tr|trieu|k|nghin|ngan)",
        norm,
    )
    if range_match:
        n1, u1, n2, u2 = range_match.groups()
        u1 = u1 or u2
        p1 = _parse_number_vnd(n1, u1)
        p2 = _parse_number_vnd(n2, u2)
        min_price, max_price = min(p1, p2), max(p1, p2)
    else:
        under_match = re.search(
            r"(?:duoi|<=|khong qua|toi da|it hon|thap hon)\s*(\d+(?:[.,]\d+)?)\s*(tr|trieu|k|nghin|ngan)",
            norm,
        )
        over_match = re.search(
            r"(?:tren|>=|tu|hon|toi thieu)\s*(\d+(?:[.,]\d+)?)\s*(tr|trieu|k|nghin|ngan)",
            norm,
        )
        approx_match = re.search(
            r"(?:tam|khoang|ngan sach|gia)\s*(\d+(?:[.,]\d+)?)\s*(tr|trieu|k|nghin|ngan)",
            norm,
        )
        if under_match:
            max_price = _parse_number_vnd(under_match.group(1), under_match.group(2))
        if over_match:
            min_price = _parse_number_vnd(over_match.group(1), over_match.group(2))
        if not under_match and not over_match and approx_match:
            mid = _parse_number_vnd(approx_match.group(1), approx_match.group(2))
            min_price = max(0, int(mid * 0.65))
            max_price = int(mid * 1.25)

    cat_hints = [
        slug for slug, kws in CATEGORY_KEYWORDS.items() if any(kw in norm for kw in kws)
    ]
    space_hints = [
        sp for sp, kws in SPACE_KEYWORDS.items() if any(kw in norm for kw in kws)
    ]

    # Detect pure out-of-catalog product requests (only when no bamboo/decor keywords present)
    has_decor_signal = bool(cat_hints or space_hints or any(w in norm for w in ("tre", "nua", "may", "decor", "thu cong", "bao quan", "voucher", "ship", "lang nghe")))
    out_of_catalog = (not has_decor_signal) and any(term in norm for term in OUT_OF_CATALOG_TERMS)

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
) -> dict[str, Any]:
    """Run Hybrid BM25 + optional Vector Cosine retrieval with strict budget honesty."""
    constraints = parse_query_constraints(query)
    q_tokens = tokenize_vi(query)

    q_vec = query_vector
    if q_vec is None and index.has_vectors and ollama_url and embed_model:
        q_vec = fetch_ollama_embedding(query, ollama_url, embed_model, timeout=2.5)

    use_vectors = bool(index.has_vectors and q_vec)
    retrieval_mode = "hybrid_vector" if use_vectors else "lexical_structured"

    # Compute raw BM25 scores and normalize to [0, 1]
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

    # 2. Rank Products with strict budget enforcement (Review Focus #5)
    selected_products: list[dict[str, Any]] = []
    if not constraints["out_of_catalog"]:
        eligible = [
            p
            for p in index.product_chunks
            if _matches_budget(p, constraints["min_price"], constraints["max_price"])
        ]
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
        # If user asked purely about policy/care with no product intent and low lexical product match, keep cards minimal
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
    }
