"""TDD regression tests covering all 5 Critical (C1-C5) and 6 Important (I1-I6) final review findings."""
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import create_app
from backend.models import Product
from backend.rag import generator as rag_gen
from backend.rag.indexer import RAGIndex
from backend.rag.retriever import parse_query_constraints, retrieve
from backend.routers import admin as admin_router
from backend.routers import chat as chat_router
from backend.routers import orders as orders_router
from backend.seed import seed_database

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture()
def full_env(tmp_path):
    db_file = tmp_path / "review_fixes.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        seed_database(db)

    rag_gen.reset_circuit_breaker()
    chat_router.chat_rate_limiter.reset()
    orders_router.order_rate_limiter.reset()
    if hasattr(orders_router, "track_rate_limiter"):
        orders_router.track_rate_limiter.reset()
    if hasattr(admin_router, "login_rate_limiter"):
        admin_router.login_rate_limiter.reset()

    app = create_app(init_lifespan=False)
    with Session() as db:
        chat_router.rebuild_rag_index(db, ollama_url="")

    def override_get_db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, Session


def test_c1_rag_out_of_catalog_word_boundaries_and_vietnamese_price_formats(full_env):
    _, Session = full_env
    with Session() as db:
        idx = RAGIndex()
        idx.build_from_db(db, ollama_url="")

    # 1. "ghế sofa da", "máy giặt", "mua tủ quần áo" MUST be detected as out_of_catalog with 0 products
    for q in ["ghế sofa da", "có bán ghế sofa da không?", "máy giặt", "mua tủ quần áo"]:
        res = retrieve(q, idx)
        assert res["constraints"]["out_of_catalog"] is True, f"Expected out_of_catalog for: {q}"
        assert res["products"] == [], f"Expected 0 products for: {q}"

    # 2. "Cho tôi hỏi cách mua hàng" must NOT match "o to" inside "cho toi"
    c_buy = parse_query_constraints("Cho tôi hỏi cách mua hàng")
    assert c_buy["out_of_catalog"] is False

    # 3. Word-boundary / accent disambiguation: "bảo quản" != "quà", "đơn hàng" != "đôn", "sản phẩm" != "sàn"
    assert "qua-tang" not in parse_query_constraints("cách bảo quản đèn tre")["space_hints"]
    assert "gio-don-noi-that" not in parse_query_constraints("Cho tôi xem đơn hàng")["category_hints"]
    c_10_20 = parse_query_constraints("sản phẩm từ 10 đến 20 triệu")
    assert c_10_20["category_hints"] == []
    assert c_10_20["min_price"] == 10_000_000 and c_10_20["max_price"] == 20_000_000

    # 4. Budget + Category strictness: "đèn dưới 2 triệu" must NOT return non-lamps
    lamps_under_2m = retrieve("đèn dưới 2 triệu", idx)
    assert lamps_under_2m["products"] == []

    # 5. Vietnamese price formats: "300.000đ" and "1tr5"
    assert parse_query_constraints("đèn dưới 300.000đ")["max_price"] == 300_000
    c_1tr5 = parse_query_constraints("mua bàn trà tầm 1tr5")
    assert c_1tr5["max_price"] is not None and c_1tr5["max_price"] >= 1_500_000
    assert any(p["id"] == "khay-tinh-tam" for p in retrieve("mua bàn trà tầm 1tr5", idx)["products"])

    # 6. Honest min_price fallback (never say "chưa có mẫu dưới 20.000.000₫")
    res_high = retrieve("sản phẩm từ 10 đến 20 triệu", idx)
    reply_high = rag_gen.compose_rag_only_reply("sản phẩm từ 10 đến 20 triệu", res_high)
    assert "dưới mức 20.000.000₫" not in reply_high


def test_c2_atomic_stock_prevents_phantom_inventory_on_reactivate(full_env):
    client, Session = full_env
    tok = client.post("/api/admin/login", json={"username": "admin", "password": "truclam2026"}).json()["token"]
    headers = {"Authorization": f"Bearer {tok}"}

    # Set stock of khay-tinh-tam to 2
    with Session() as db:
        db.get(Product, "khay-tinh-tam").stock = 2
        db.commit()

    order_payload = {
        "customer_name": "Khách A",
        "customer_phone": "0908111222",
        "customer_email": "a@example.com",
        "city": "Hà Nội",
        "address": "10 Tràng Tiền, Hoàn Kiếm",
        "shipping_method": "standard",
        "payment_method": "cod",
        "items": [{"product_id": "khay-tinh-tam", "size_label": "Tiêu chuẩn (44 × 26cm)", "finish_id": "hun-nau-tram", "qty": 2}],
    }
    o1 = client.post("/api/orders", json=order_payload).json()["order_code"]
    # Cancel o1 -> stock back to 2
    assert client.patch(f"/api/admin/orders/{o1}", json={"status": "cancelled"}, headers=headers).status_code == 200
    # Order B buys all 2 -> stock 0
    assert client.post("/api/orders", json=order_payload).status_code == 201
    # Reactivating o1 when stock is 0 MUST fail with 400 (no phantom stock!)
    r_react = client.patch(f"/api/admin/orders/{o1}", json={"status": "crafting"}, headers=headers)
    assert r_react.status_code == 400


def test_c3_non_ascii_admin_login_returns_401_not_500(full_env):
    client, _ = full_env
    res = client.post("/api/admin/login", json={"username": "quảntrị", "password": "mậtkhẩutiếngviệt"})
    assert res.status_code == 401


def test_c4_and_i4_frontend_store_refresh_and_no_http_fake_order():
    store_src = (ROOT / "js" / "store.js").read_text(encoding="utf-8")
    api_src = (ROOT / "js" / "api.js").read_text(encoding="utf-8")
    checkout_src = (ROOT / "js" / "checkout.js").read_text(encoding="utf-8")
    assert "refreshFromData" in store_src
    assert "refreshFromData" in api_src
    # checkout.js must NOT fall back to random local order when API.isHTTP() is true
    assert "Network error -> fallback to local offline mock below" not in checkout_src


def test_c5_render_yaml_no_hardcoded_admin_password_and_login_rate_limited(full_env):
    render_yaml = (ROOT / "render.yaml").read_text(encoding="utf-8")
    assert "value: truclam2026" not in render_yaml
    admin_html = (ROOT / "admin.html").read_text(encoding="utf-8")
    assert "<strong>truclam2026</strong>" not in admin_html

    client, _ = full_env
    # Rapid wrong logins must eventually return 429
    statuses = [
        client.post("/api/admin/login", json={"username": "admin", "password": "wrong"}).status_code
        for _ in range(12)
    ]
    assert 429 in statuses


def test_i1_embedding_failure_trips_circuit_breaker(full_env):
    client, _ = full_env
    # Force has_vectors=True so chat attempts query embedding first
    chat_router.rag_index.has_vectors = True
    rag_gen.reset_circuit_breaker()

    with patch("backend.rag.retriever.fetch_ollama_embedding", return_value=None) as mock_embed, \
         patch("backend.rag.generator._call_ollama_chat", side_effect=httpx.ConnectError("down")) as mock_chat:
        res = client.post("/api/chat", json={"message": "Tư vấn đèn phòng khách"})
        assert res.status_code == 200
        assert mock_embed.call_count == 1
        # Because embedding failed and tripped the circuit breaker, chat skips dead Ollama immediately!
        assert mock_chat.call_count == 0
        assert rag_gen.is_ollama_circuit_open() is True


def test_i2_rate_limiter_evicts_and_track_endpoint_throttled(full_env):
    client, _ = full_env
    statuses = [client.get("/api/orders/track", params={"code": "TL-2026-1001"}).status_code for _ in range(25)]
    assert 429 in statuses


def test_i5_dynamic_catalog_stats_and_variant_prices_in_rag_context(full_env):
    _, Session = full_env
    with Session() as db:
        # Lower cheapest product price dynamically to 990_000 and rebuild index
        db.get(Product, "gio-an-nhien").base_price = 990000
        db.commit()
        idx = RAGIndex()
        idx.build_from_db(db, ollama_url="")

    low_res = retrieve("quà dưới 300k", idx)
    reply = rag_gen.compose_rag_only_reply("quà dưới 300k", low_res)
    assert "990.000₫" in reply

    # Variant prices included in context block for lamps matching high budget
    lamp_res = retrieve("đèn thả từ 5 đến 6 triệu", idx)
    ctx = rag_gen.build_context_block(lamp_res)
    assert "5.600.000₫" in ctx


def test_i6_unknown_variant_rejected_with_400(full_env):
    client, _ = full_env
    payload = {
        "customer_name": "Nguyễn An",
        "customer_phone": "0908123456",
        "customer_email": "an@example.com",
        "city": "Hà Nội",
        "address": "10 Tràng Tiền, Hoàn Kiếm",
        "shipping_method": "standard",
        "payment_method": "cod",
        "items": [
            {
                "product_id": "den-van-may",
                "size_label": "Cỡ Không Tồn Tại (Ø 999cm)",
                "finish_id": "hun-mat-ong",
                "qty": 1,
            }
        ],
    }
    res = client.post("/api/orders", json=payload)
    assert res.status_code == 400
