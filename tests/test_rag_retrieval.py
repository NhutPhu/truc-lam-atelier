"""Tests for Task 4: Vietnamese query constraint parser, BM25 + Cosine Hybrid RAG retrieval, and budget honesty."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.database import Base
from backend.rag.indexer import RAGIndex
from backend.rag.retriever import cosine_similarity, parse_query_constraints, retrieve
from backend.seed import seed_database


@pytest.fixture()
def seeded_index(tmp_path):
    db_file = tmp_path / "rag_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        seed_database(db)
        idx = RAGIndex()
        idx.build_from_db(db, ollama_url="")
        yield idx


def test_parse_query_constraints_vietnamese_budget_and_intents():
    c1 = parse_query_constraints("Tìm quà tân gia dưới 2 triệu")
    assert c1["max_price"] == 2000000
    assert c1["min_price"] is None
    assert "qua-tang" in c1["space_hints"]

    c2 = parse_query_constraints("Đèn thả phòng khách từ 3 đến 5 triệu")
    assert c2["min_price"] == 3000000
    assert c2["max_price"] == 5000000
    assert "den-dieu-khac" in c2["category_hints"]
    assert "phong-khach" in c2["space_hints"]

    c3 = parse_query_constraints("Có quà gì dưới 300k không?")
    assert c3["max_price"] == 300000

    c4 = parse_query_constraints("Tầm 1.5tr mua bình hoa nào đẹp?")
    assert c4["max_price"] is not None and 1500000 <= c4["max_price"] <= 2000000
    assert "binh-tuong-tre" in c4["category_hints"]


def test_retrieve_respects_budget_and_finds_relevant_guides(seeded_index):
    res = retrieve("Tìm quà tân gia dưới 2 triệu", seeded_index)
    assert len(res["products"]) >= 1
    assert len(res["products"]) <= 3
    for p in res["products"]:
        assert p["price"] <= 2000000
    guide_ids = [g["id"] for g in res["guides"]]
    assert "guide-qua-tang" in guide_ids


def test_retrieve_honesty_for_impossible_low_budget_and_out_of_catalog(seeded_index):
    # Review Focus #5: never return products above impossible 15k budget
    res = retrieve("Quà tặng dưới 15k", seeded_index)
    assert res["products"] == []
    assert res["constraints"]["max_price"] == 15000

    # Care policy query surfaces care guide
    care_res = retrieve("Cách bảo quản đèn tre chống ẩm mốc", seeded_index)
    assert any(g["id"] == "guide-bao-quan" for g in care_res["guides"])


def test_hybrid_cosine_vector_scoring(seeded_index):
    assert pytest.approx(cosine_similarity([1.0, 0.0], [1.0, 0.0])) == 1.0
    assert pytest.approx(cosine_similarity([1.0, 0.0], [0.0, 1.0])) == 0.0

    # Inject synthetic unit vectors so `tuong-dong-chay` matches query vector directly
    for ch in seeded_index.chunks:
        ch.vector = [1.0, 0.0] if ch.id == "product:tuong-dong-chay" else [0.0, 1.0]
    seeded_index.has_vectors = True

    res = retrieve("tác phẩm trưng bày đặc biệt", seeded_index, query_vector=[1.0, 0.0])
    assert res["retrieval_mode"] == "hybrid_vector"
    assert res["products"][0]["id"] == "tuong-dong-chay"
