"""TRÚC LÂM Atelier FastAPI application entrypoint (API + RAG Chatbot + Static Storefront)."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.auth import is_request_admin_device_authorized
from backend.config import PROJECT_ROOT, get_settings
from backend.database import SessionLocal, init_db
from backend.routers import admin, catalog, chat, customer_auth, orders, payments
from backend.seed import seed_database

ALLOWED_HTML_PAGES = {
    "index.html",
    "shop.html",
    "product.html",
    "checkout.html",
    "track.html",
    "admin.html",
    "account.html",
    "payment-result.html",
    "payment-sandbox.html",
    "policy.html",
}


def create_app(init_lifespan: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if init_lifespan:
            init_db()
            with SessionLocal() as db:
                seed_database(db)
                chat.rebuild_rag_index(db)
        yield

    application = FastAPI(
        title="Nếp Tre - Nền tảng thương mại điện tử thủ công tre nứa",
        description="REST API bán lẻ trực tuyến sản phẩm thủ công mỹ nghệ và gia dụng tre nứa Nếp Tre, tích hợp VNPay, VietQR, gửi email xác nhận và Chatbot RAG.",
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(GZipMiddleware, minimum_size=500)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def add_cache_headers(request: Request, call_next):
        response = await call_next(request)
        if request.method == "GET" and response.status_code == 200:
            path = request.url.path
            if path.startswith("/assets/"):
                response.headers.setdefault("Cache-Control", "public, max-age=604800, stale-while-revalidate=86400")
            elif path.startswith("/css/") or path.startswith("/js/"):
                response.headers.setdefault("Cache-Control", "public, no-cache")
            elif path == "/api/catalog":
                response.headers.setdefault("Cache-Control", "public, max-age=30")
        return response

    # Wire Admin product/AI-settings updates -> automatic RAG index refresh
    admin.set_reindex_callback(lambda db, reset_breaker=False: chat.rebuild_rag_index(db, reset_breaker=reset_breaker))

    @application.api_route("/api/health", methods=["GET", "HEAD"], tags=["System"])
    def health_check():
        settings = get_settings()
        rag = chat.get_rag_status()
        return {
            "status": "ok",
            "service": "truc-lam-atelier",
            "llm_provider": settings.LLM_PROVIDER,
            "db_scheme": settings.DATABASE_URL.split(":", 1)[0],
            "rag": rag,
        }

    application.include_router(catalog.router)
    application.include_router(customer_auth.router)
    application.include_router(orders.router)
    application.include_router(payments.router)
    application.include_router(admin.router)
    application.include_router(chat.router)

    # Mount static storefront folders (zero CORS, single URL deploy on Render Free)
    for folder in ("assets", "css", "js"):
        dir_path = PROJECT_ROOT / folder
        if dir_path.is_dir():
            application.mount(f"/{folder}", StaticFiles(directory=str(dir_path)), name=folder)

    @application.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def serve_root():
        return FileResponse(PROJECT_ROOT / "index.html")

    @application.get("/{page_name}", include_in_schema=False)
    def serve_html_page(page_name: str, request: Request):
        if page_name == "admin.html" and not is_request_admin_device_authorized(request):
            raise HTTPException(status_code=404, detail="Không tìm thấy trang yêu cầu.")
        if page_name in ALLOWED_HTML_PAGES:
            target = PROJECT_ROOT / page_name
            if target.is_file():
                resp = FileResponse(target)
                if page_name == "admin.html":
                    resp.headers["Cache-Control"] = "no-store"
                return resp
        raise HTTPException(status_code=404, detail="Không tìm thấy trang yêu cầu.")

    return application


app = create_app()
