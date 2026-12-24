"""Tests for Task 5: Grounded RAG Chat API, Ollama circuit breaker, budget honesty, rate limit, and static serving."""
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base, get_db
from backend.main import create_app
from backend.models import ChatLog
from backend.rag import generator as rag_gen
from backend.routers import chat as chat_router
from backend.seed import seed_database


@pytest.fixture()
def chat_env(tmp_path):
    db_file = tmp_path / "chat_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        seed_database(db)

    rag_gen.reset_circuit_breaker()
    chat_router.chat_rate_limiter.reset()

    app = create_app(init_lifespan=False)
    with Session() as db:
        chat_router.rebuild_rag_index(db, ollama_url="")

    def override_get_db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, Session


def test_chat_returns_grounded_products_and_logs_conversation(chat_env):
    client, Session = chat_env
    with patch("backend.rag.generator._call_ollama_chat", side_effect=httpx.ConnectError("offline")):
        res = client.post(
            "/api/chat",
            json={"message": "Tư vấn đèn thả phòng khách tầm 4 triệu", "session_id": "sess-1"},
        )
    assert res.status_code == 200
    body = res.json()
    assert len(body["reply"]) > 20
    assert any(p["id"] == "den-van-may" for p in body["products"])
    assert len(body["sources"]) >= 1
    assert body["provider_used"] == "rag_only"

    with Session() as db:
        logs = db.query(ChatLog).all()
        assert len(logs) == 1
        assert logs[0].session_id == "sess-1"
        assert "den-van-may" in logs[0].recommended_product_ids_json


def test_ollama_circuit_breaker_fast_fails_subsequent_requests(chat_env):
    client, _ = chat_env
    with patch("backend.rag.generator._call_ollama_chat", side_effect=httpx.ConnectError("down")) as mock_ollama:
        r1 = client.post("/api/chat", json={"message": "Quà tân gia dưới 2 triệu"})
        r2 = client.post("/api/chat", json={"message": "Cách bảo quản đèn tre?"})
        assert r1.status_code == 200
        assert r2.status_code == 200
        # Circuit breaker trips after r1 fails so r2 skips calling Ollama altogether (Review Focus #4)
        assert mock_ollama.call_count == 1


def test_chat_honest_out_of_budget_and_validation_and_rate_limit(chat_env):
    client, _ = chat_env
    with patch("backend.rag.generator._call_ollama_chat", side_effect=httpx.ConnectError("offline")):
        r_low = client.post("/api/chat", json={"message": "Tìm quà tặng dưới 300k"})
    assert r_low.status_code == 200
    low_body = r_low.json()
    assert low_body["products"] == []
    assert "300" in low_body["reply"] or "1.350.000" in low_body["reply"]

    # Empty or > 500 char rejected with 422
    assert client.post("/api/chat", json={"message": "   "}).status_code == 422
    assert client.post("/api/chat", json={"message": "a" * 501}).status_code == 422

    # Rate limit: 15 requests/min -> 16th returns 429
    chat_router.chat_rate_limiter.reset()
    with patch("backend.rag.generator._call_ollama_chat", side_effect=httpx.ConnectError("offline")):
        for _ in range(15):
            assert client.post("/api/chat", json={"message": "Xin chào"}).status_code == 200
        assert client.post("/api/chat", json={"message": "Xin chào"}).status_code == 429


def test_static_frontend_root_serves_index_html(chat_env):
    client, _ = chat_env
    res = client.get("/")
    assert res.status_code == 200
    assert "Nếp Tre" in res.text
    assert client.head("/api/health").status_code == 200
    assert client.head("/").status_code == 200
