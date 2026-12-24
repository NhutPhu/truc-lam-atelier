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
    PUBLIC_BASE_URL: str
    LLM_PROVIDER: str
    OLLAMA_BASE_URL: str
    OLLAMA_CHAT_MODEL: str
    OLLAMA_EMBED_MODEL: str
    GROQ_API_KEY: str
    GROQ_MODEL: str
    # VNPay Sandbox 2.1.0
    VNP_TMN_CODE: str
    VNP_HASH_SECRET: str
    VNP_PAYMENT_URL: str
    # VietQR Dynamic (NAPAS / img.vietqr.io)
    VIETQR_BANK_ID: str
    VIETQR_ACCOUNT_NO: str
    VIETQR_ACCOUNT_NAME: str
    VIETQR_TEMPLATE: str
    # Email (Brevo HTTPS API or Gmail SMTP SSL)
    BREVO_API_KEY: str
    MAIL_FROM_EMAIL: str
    MAIL_FROM_NAME: str
    SMTP_HOST: str
    SMTP_PORT: int
    SMTP_USER: str
    SMTP_PASSWORD: str
    ADMIN_DEVICE_KEY: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        DATABASE_URL=os.getenv("DATABASE_URL", "sqlite:///./truc_lam.db").strip() or "sqlite:///./truc_lam.db",
        ADMIN_PASSWORD=os.getenv("ADMIN_PASSWORD", "truclam2026").strip() or "truclam2026",
        ADMIN_DEVICE_KEY=os.getenv("ADMIN_DEVICE_KEY", "").strip(),
        SECRET_KEY=os.getenv("SECRET_KEY", "truc-lam-atelier-dev-secret-key-2026").strip() or "truc-lam-atelier-dev-secret-key-2026",
        PUBLIC_BASE_URL=os.getenv("PUBLIC_BASE_URL", "").strip().rstrip("/"),
        LLM_PROVIDER=os.getenv("LLM_PROVIDER", "auto").strip().lower() or "auto",
        OLLAMA_BASE_URL=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/"),
        OLLAMA_CHAT_MODEL=os.getenv("OLLAMA_CHAT_MODEL", "qwen2.5:7b").strip() or "qwen2.5:7b",
        OLLAMA_EMBED_MODEL=os.getenv("OLLAMA_EMBED_MODEL", "bge-m3").strip() or "bge-m3",
        GROQ_API_KEY=os.getenv("GROQ_API_KEY", "").strip(),
        GROQ_MODEL=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip() or "llama-3.3-70b-versatile",
        VNP_TMN_CODE=os.getenv("VNP_TMN_CODE", "").strip(),
        VNP_HASH_SECRET=os.getenv("VNP_HASH_SECRET", "").strip(),
        VNP_PAYMENT_URL=os.getenv("VNP_PAYMENT_URL", "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html").strip() or "https://sandbox.vnpayment.vn/paymentv2/vpcpay.html",
        VIETQR_BANK_ID=os.getenv("VIETQR_BANK_ID", "VCB").strip() or "VCB",
        VIETQR_ACCOUNT_NO=os.getenv("VIETQR_ACCOUNT_NO", "00110068241988").strip() or "00110068241988",
        VIETQR_ACCOUNT_NAME=os.getenv("VIETQR_ACCOUNT_NAME", "TRUC LAM ATELIER").strip() or "TRUC LAM ATELIER",
        VIETQR_TEMPLATE=os.getenv("VIETQR_TEMPLATE", "compact2").strip() or "compact2",
        BREVO_API_KEY=os.getenv("BREVO_API_KEY", "").strip(),
        MAIL_FROM_EMAIL=os.getenv("MAIL_FROM_EMAIL", "").strip(),
        MAIL_FROM_NAME=os.getenv("MAIL_FROM_NAME", "Nếp Tre").strip() or "Nếp Tre",
        SMTP_HOST=os.getenv("SMTP_HOST", "smtp.gmail.com").strip() or "smtp.gmail.com",
        SMTP_PORT=int(os.getenv("SMTP_PORT", "465").strip() or "465"),
        SMTP_USER=os.getenv("SMTP_USER", "").strip(),
        SMTP_PASSWORD=os.getenv("SMTP_PASSWORD", "").strip(),
    )
