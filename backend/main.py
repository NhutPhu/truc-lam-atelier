"""TRÚC LÂM Atelier FastAPI application entrypoint."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import get_settings
from backend.database import SessionLocal, init_db
from backend.routers import admin, catalog, orders
from backend.seed import seed_database


def create_app(init_lifespan: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if init_lifespan:
            init_db()
            with SessionLocal() as db:
                seed_database(db)
        yield

    application = FastAPI(
        title="TRÚC LÂM Atelier — E-Commerce & RAG Chatbot API",
        description="REST API thương mại điện tử decor tre nứa thủ công cao cấp & Chatbot tư vấn decor dùng Local AI (Ollama) + Hybrid RAG.",
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/api/health", tags=["System"])
    def health_check():
        settings = get_settings()
        return {
            "status": "ok",
            "service": "truc-lam-atelier",
            "llm_provider": settings.LLM_PROVIDER,
            "db_scheme": settings.DATABASE_URL.split(":", 1)[0],
        }

    application.include_router(catalog.router)
    application.include_router(orders.router)
    application.include_router(admin.router)

    return application


app = create_app()
