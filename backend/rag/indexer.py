"""Lightweight Hybrid RAG indexer: DB products + decor guides -> BM25 stats + optional Ollama embeddings."""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy.orm import Session

from backend.config import PROJECT_ROOT
from backend.models import Product
from backend.services.pricing import normalize_vi, serialize_product

KNOWLEDGE_PATH = PROJECT_ROOT / "backend" / "knowledge" / "decor_guide.json"
EMBED_CACHE_PATH = PROJECT_ROOT / "backend" / "rag" / ".embed_cache.json"

VI_STOPWORDS = {
    "va", "cua", "cho", "voi", "la", "cac", "nhung", "mot", "duoc", "trong",
    "tren", "tu", "den", "tai", "khi", "co", "khong", "hay", "hoac", "nhu",
    "nay", "do", "toi", "minh", "ban", "tui", "em", "anh", "chi", "gi", "nao",
    "can", "muon", "tim", "xem", "xin", "chao", "hoi", "ve", "giup", "nhe",
}


def tokenize_vi(text: str) -> list[str]:
    """Accent-insensitive Vietnamese unigrams + informative bigrams."""
    norm = normalize_vi(text)
    raw_words = re.findall(r"[a-z0-9]+", norm)
    words = [w for w in raw_words if len(w) >= 2 and w not in VI_STOPWORDS]
    bigrams = [f"{words[i]}_{words[i + 1]}" for i in range(len(words) - 1)]
    return words + bigrams


@dataclass
class RAGChunk:
    id: str
    kind: str  # 'product' | 'guide'
    title: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    tokens: list[str] = field(default_factory=list)
    term_freqs: Counter = field(default_factory=Counter)
    length: int = 0
    vector: list[float] | None = None


def _load_embed_cache() -> dict[str, list[float]]:
    try:
        if EMBED_CACHE_PATH.is_file():
            return json.loads(EMBED_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _save_embed_cache(cache: dict[str, list[float]]) -> None:
    try:
        EMBED_CACHE_PATH.write_text(json.dumps(cache), encoding="utf-8")
    except Exception:
        pass


def fetch_ollama_embedding(text: str, ollama_url: str, embed_model: str, timeout: float = 3.5) -> list[float] | None:
    """Call Ollama /api/embed (or legacy /api/embeddings) with short timeout."""
    base = (ollama_url or "").strip().rstrip("/")
    if not base or not embed_model:
        return None
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=2.5)) as client:
            r = client.post(f"{base}/api/embed", json={"model": embed_model, "input": text})
            if r.status_code == 200:
                data = r.json()
                embs = data.get("embeddings")
                if isinstance(embs, list) and embs and isinstance(embs[0], list):
                    return [float(x) for x in embs[0]]
            # Legacy Ollama endpoint fallback
            r2 = client.post(f"{base}/api/embeddings", json={"model": embed_model, "prompt": text})
            if r2.status_code == 200:
                emb = r2.json().get("embedding")
                if isinstance(emb, list) and emb:
                    return [float(x) for x in emb]
    except Exception:
        return None
    return None


def _build_product_chunk(prod: Product) -> RAGChunk:
    data = serialize_product(prod)
    sizes_text = "; ".join(
        f"{s['label']} ({prod.base_price + int(s.get('priceDelta', 0)):,}₫, {s.get('dimensions', prod.dimensions)})"
        for s in data["sizes"]
    )
    spaces_text = ", ".join(data["spaces"])
    finishes_text = ", ".join(data["finishes"])
    content = (
        f"Sản phẩm: {prod.name} (Mã {prod.sku}, danh mục {prod.category_slug}). "
        f"Giá gốc: {prod.base_price:,}₫. Kích thước & các phiên bản: {sizes_text}. "
        f"Tồn kho: {prod.stock} sản phẩm. Không gian phù hợp: {spaces_text}. "
        f"Tông hoàn thiện tre: {finishes_text}. "
        f"Chất liệu: {prod.material}. Nghệ nhân: {prod.artisan} ({prod.village}, {prod.craft_hours} giờ đan tay). "
        f"Mô tả: {prod.short_desc} Câu chuyện: {prod.story} Bảo quản: {prod.care}"
    )
    tokens = tokenize_vi(content)
    return RAGChunk(
        id=f"product:{prod.id}",
        kind="product",
        title=f"Sản phẩm: {prod.name}",
        content=content,
        metadata={
            "product": data,
            "product_id": prod.id,
            "price": prod.base_price,
            "max_variant_price": max(
                prod.base_price + int(s.get("priceDelta", 0)) for s in data["sizes"]
            ),
            "category": prod.category_slug,
            "spaces": data["spaces"],
            "finishes": data["finishes"],
            "stock": prod.stock,
        },
        tokens=tokens,
        term_freqs=Counter(tokens),
        length=len(tokens),
    )


def _build_guide_chunks() -> list[RAGChunk]:
    if not KNOWLEDGE_PATH.is_file():
        return []
    raw_guides = json.loads(KNOWLEDGE_PATH.read_text(encoding="utf-8"))
    chunks: list[RAGChunk] = []
    for g in raw_guides:
        full_text = f"{g['title']}. {' '.join(g.get('tags', []))}. {g['content']}"
        tokens = tokenize_vi(full_text)
        chunks.append(
            RAGChunk(
                id=g["id"],
                kind="guide",
                title=f"Kiến thức: {g['title']}",
                content=g["content"],
                metadata={"guide_id": g["id"], "guide_title": g["title"], "tags": g.get("tags", [])},
                tokens=tokens,
                term_freqs=Counter(tokens),
                length=len(tokens),
            )
        )
    return chunks


class RAGIndex:
    """In-memory BM25 + optional vector index kept under ~5MB RAM."""

    def __init__(self) -> None:
        self.chunks: list[RAGChunk] = []
        self.product_chunks: list[RAGChunk] = []
        self.guide_chunks: list[RAGChunk] = []
        self.idf: dict[str, float] = {}
        self.avgdl: float = 1.0
        self.has_vectors: bool = False
        self.embed_model: str = ""
        self.catalog_stats: dict[str, Any] = {
            "count": 0,
            "min_price": 0,
            "max_price": 0,
            "cheapest": [],
        }

    def build_from_db(
        self,
        db: Session,
        ollama_url: str | None = None,
        embed_model: str | None = None,
    ) -> dict[str, Any]:
        active_products = (
            db.query(Product)
            .filter(Product.is_active.is_(True))
            .order_by(Product.is_featured.desc(), Product.base_price.asc())
            .all()
        )
        new_product_chunks = [_build_product_chunk(p) for p in active_products]
        new_guide_chunks = _build_guide_chunks()
        new_chunks = new_product_chunks + new_guide_chunks

        # Dynamic catalog stats for honest RAG fallback & prompts (I5)
        sorted_by_price = sorted(active_products, key=lambda p: p.base_price)
        new_stats = {
            "count": len(active_products),
            "min_price": sorted_by_price[0].base_price if sorted_by_price else 0,
            "max_price": sorted_by_price[-1].base_price if sorted_by_price else 0,
            "cheapest": [
                {"id": p.id, "name": p.name, "price": p.base_price}
                for p in sorted_by_price[:2]
            ],
        }

        # Precompute BM25 IDF & average document length
        n_docs = max(1, len(new_chunks))
        df: Counter[str] = Counter()
        total_len = 0
        for ch in new_chunks:
            total_len += ch.length
            for term in set(ch.tokens):
                df[term] += 1
        new_avgdl = max(1.0, total_len / n_docs)
        new_idf = {
            term: math.log(1.0 + (n_docs - freq + 0.5) / (freq + 0.5))
            for term, freq in df.items()
        }

        # Optional Ollama vector embeddings with disk cache
        new_has_vectors = False
        if ollama_url and embed_model and new_chunks:
            cache = _load_embed_cache()
            cache_dirty = False
            vectors_ok = 0

            for ch in new_chunks:
                digest = hashlib.sha256(f"{embed_model}::{ch.content}".encode("utf-8")).hexdigest()[:24]
                if digest in cache:
                    ch.vector = cache[digest]
                    vectors_ok += 1
                else:
                    vec = fetch_ollama_embedding(ch.content, ollama_url, embed_model)
                    if vec is None:
                        break
                    ch.vector = vec
                    cache[digest] = vec
                    cache_dirty = True
                    vectors_ok += 1

            if cache_dirty:
                _save_embed_cache(cache)
            new_has_vectors = vectors_ok == len(new_chunks)

        # Atomic field swap (safe for concurrent readers when paired with lock in chat.py)
        self.product_chunks = new_product_chunks
        self.guide_chunks = new_guide_chunks
        self.chunks = new_chunks
        self.idf = new_idf
        self.avgdl = new_avgdl
        self.has_vectors = new_has_vectors
        self.embed_model = embed_model or ""
        self.catalog_stats = new_stats

        return {
            "reindex_ok": True,
            "total_chunks": len(self.chunks),
            "product_chunks": len(self.product_chunks),
            "guide_chunks": len(self.guide_chunks),
            "has_vectors": self.has_vectors,
        }
