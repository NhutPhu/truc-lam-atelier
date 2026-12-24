"""Application settings loaded from environment variables / .env."""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    DATABASE_URL: str
    ADMIN_PASSWORD: str
    SECRET_KEY: str
    LLM_PROVIDER: str
    OLLAMA_BASE_URL: str
    OLLAMA_CHAT_MODEL: str
    OLLAMA_EMBED_MODEL: str
    GROQ_API_KEY: str
    GROQ_MODEL: str


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        DATABASE_URL=os.getenv("DATABASE_URL", "sqlite:///./truc_lam.db").strip() or "sqlite:///./truc_lam.db",
        ADMIN_PASSWORD=os.getenv("ADMIN_PASSWORD", "truclam2026").strip() or "truclam2026",
        SECRET_KEY=os.getenv("SECRET_KEY", "truc-lam-atelier-dev-secret-key-2026").strip() or "truc-lam-atelier-dev-secret-key-2026",
        LLM_PROVIDER=os.getenv("LLM_PROVIDER", "auto").strip().lower() or "auto",
        OLLAMA_BASE_URL=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/"),
        OLLAMA_CHAT_MODEL=os.getenv("OLLAMA_CHAT_MODEL", "qwen2.5:7b").strip() or "qwen2.5:7b",
        OLLAMA_EMBED_MODEL=os.getenv("OLLAMA_EMBED_MODEL", "bge-m3").strip() or "bge-m3",
        GROQ_API_KEY=os.getenv("GROQ_API_KEY", "").strip(),
        GROQ_MODEL=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip() or "llama-3.3-70b-versatile",
    )
