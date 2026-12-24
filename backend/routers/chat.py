"""RAG Chatbot API route with IP rate limiting, thread-safe index swap, circuit breaker, and conversation logging."""
from __future__ import annotations

import threading
import time

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.database import get_db
from backend.models import ChatLog
from backend.rag.generator import (
    generate_rag_reply,
    is_ollama_circuit_open,
    reset_circuit_breaker,
    trip_ollama_circuit,
)
from backend.rag.indexer import RAGIndex
from backend.rag.retriever import retrieve
from backend.rate_limit import RateLimiter, client_ip
from backend.routers.admin import get_runtime_ai_settings
from backend.schemas import ChatRequest

router = APIRouter(prefix="/api", tags=["Chatbot RAG"])

chat_rate_limiter = RateLimiter(max_requests=15, window_seconds=60)
_index_lock = threading.Lock()
rag_index = RAGIndex()


def rebuild_rag_index(db: Session, ollama_url: str | None = None, reset_breaker: bool = False) -> dict:
    """Build fresh RAGIndex snapshot and swap atomically under lock (I3)."""
    global rag_index
    if reset_breaker:
        reset_circuit_breaker()
    runtime = get_runtime_ai_settings(db)
    target_url = runtime["ollama_base_url"] if ollama_url is None else ollama_url
    effective_embed_url = "" if is_ollama_circuit_open() else target_url
    embed_model = get_settings().OLLAMA_EMBED_MODEL

    fresh = RAGIndex()
    stats = fresh.build_from_db(db, ollama_url=effective_embed_url, embed_model=embed_model)
    if effective_embed_url and embed_model and not stats["has_vectors"]:
        trip_ollama_circuit()

    with _index_lock:
        rag_index = fresh
    return stats


def get_rag_status() -> dict:
    with _index_lock:
        idx = rag_index
    return {
        "total_chunks": len(idx.chunks),
        "product_chunks": len(idx.product_chunks),
        "guide_chunks": len(idx.guide_chunks),
        "has_vectors": idx.has_vectors,
        "ollama_circuit_open": is_ollama_circuit_open(),
    }


@router.post("/chat")
def chat_with_rag(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    chat_rate_limiter.check(client_ip(request))
    t0 = time.monotonic()

    runtime = get_runtime_ai_settings(db)
    with _index_lock:
        current_idx = rag_index

    if not current_idx.chunks:
        rebuild_rag_index(db, ollama_url=runtime["ollama_base_url"])
        with _index_lock:
            current_idx = rag_index

    embed_url = "" if is_ollama_circuit_open() else runtime["ollama_base_url"]
    retrieval = retrieve(
        query=payload.message,
        index=current_idx,
        ollama_url=embed_url,
        embed_model=get_settings().OLLAMA_EMBED_MODEL,
        on_embed_failure=trip_ollama_circuit,
    )

    history_dicts = [{"role": t.role, "content": t.content} for t in payload.history[-6:]]
    gen = generate_rag_reply(
        message=payload.message,
        history=history_dicts,
        retrieval=retrieval,
        settings_override=runtime,
    )

    latency_ms = int((time.monotonic() - t0) * 1000)
    product_cards = [
        {
            "id": p["id"],
            "sku": p["sku"],
            "name": p["name"],
            "price": p["price"],
            "image": p["image"],
            "dimensions": p["dimensions"],
            "village": p["village"],
            "stock": p.get("stock", 0),
        }
        for p in retrieval["products"]
    ]

    log_row = ChatLog(
        session_id=payload.session_id.strip()[:64] or "anonymous",
        user_message=payload.message,
        assistant_reply=gen["reply"],
        recommended_product_ids_json=[p["id"] for p in product_cards],
        retrieved_sources_json=retrieval["sources"],
        provider_used=gen["provider_used"],
        retrieval_mode=retrieval["retrieval_mode"],
        latency_ms=latency_ms,
    )
    db.add(log_row)
    db.commit()

    return {
        "reply": gen["reply"],
        "products": product_cards,
        "sources": retrieval["sources"],
        "provider_used": gen["provider_used"],
        "retrieval_mode": retrieval["retrieval_mode"],
        "latency_ms": latency_ms,
    }
