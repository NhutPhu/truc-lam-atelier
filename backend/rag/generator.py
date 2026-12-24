"""Grounded RAG reply generator with Ollama Local AI, Groq Free fallback, Circuit Breaker, and Dynamic RAG-only Composer."""
from __future__ import annotations

import time
from typing import Any

import httpx

from backend.config import get_settings

OLLAMA_COOLDOWN_SECONDS = 60.0
_ollama_open_until: float = 0.0

SYSTEM_PROMPT = """Bạn là nhân viên tư vấn sản phẩm của Nếp Tre (nền tảng bán lẻ trực tuyến sản phẩm thủ công mỹ nghệ và gia dụng tre nứa Việt Nam).
QUY TẮC BẮT BUỘC:
1. Chỉ trích dẫn tên sản phẩm, giá bán, kích thước, chất liệu, làng nghề, mã ưu đãi, quy trình đóng gói 3 lớp, chính sách đổi trả 7 ngày và thông tin Quỹ Đồng Hành Nếp Tre (trích 2% doanh thu đơn giao thành công qua hạn đổi trả 7 ngày cho Hội Bảo trợ Người khuyết tật và Trẻ mồ côi TP. Hồ Chí Minh) có trong khối [NGỮ CẢNH RAG] bên dưới.
2. Không bịa sản phẩm, không tự ý đổi giá, không bịa tên nghệ nhân hay số liệu ngoài [NGỮ CẢNH RAG].
3. Nếu khách hỏi mức giá chưa có sản phẩm phù hợp hoặc hỏi hàng ngoài danh mục tre nứa, trả lời thẳng và nêu khoảng giá thực tế trong [NGỮ CẢNH RAG].
4. Cách viết: ngắn gọn 80 đến 140 từ bằng tiếng Việt tự nhiên, không dùng văn quảng cáo sáo rỗng, không dùng emoji và không dùng dấu gạch ngang dài."""


def reset_circuit_breaker() -> None:
    global _ollama_open_until
    _ollama_open_until = 0.0


def is_ollama_circuit_open() -> bool:
    return time.monotonic() < _ollama_open_until


def trip_ollama_circuit() -> None:
    global _ollama_open_until
    _ollama_open_until = time.monotonic() + OLLAMA_COOLDOWN_SECONDS


def format_vnd(amount: int) -> str:
    return f"{int(amount):,}".replace(",", ".") + "₫"


def _format_budget_miss_message(constraints: dict[str, Any], stats: dict[str, Any]) -> str:
    min_p = constraints.get("min_price")
    max_p = constraints.get("max_price")
    cat_hints = constraints.get("category_hints") or []
    cat_label = "trong nhóm sản phẩm bạn hỏi" if cat_hints else "tại Nếp Tre"

    if min_p is not None and max_p is not None:
        range_text = f"trong khoảng {format_vnd(min_p)} đến {format_vnd(max_p)}"
    elif max_p is not None:
        range_text = f"dưới mức {format_vnd(max_p)}"
    elif min_p is not None:
        range_text = f"từ {format_vnd(min_p)} trở lên"
    else:
        range_text = "theo điều kiện vừa nêu"

    cheapest = stats.get("cheapest") or []
    catalog_min = stats.get("min_price", 0)
    catalog_max = stats.get("max_price", 0)

    if cheapest:
        examples = " và ".join(f"{c['name']} ({format_vnd(c['price'])})" for c in cheapest)
        range_info = (
            f"Danh mục {stats.get('count', 0)} sản phẩm hiện có giá từ {format_vnd(catalog_min)} đến {format_vnd(catalog_max)}, "
            f"thấp nhất là {examples}."
        )
    else:
        range_info = "Bạn có thể xem danh mục đầy đủ trên trang Sản phẩm."

    return (
        f"Hiện các sản phẩm tre nứa {cat_label} chưa có mẫu nào {range_text}. "
        f"{range_info} Khi đặt hàng, bạn có thể nhập mã NEPTRE10 để giảm 10% giá sản phẩm."
    )


def build_context_block(retrieval: dict[str, Any]) -> str:
    parts: list[str] = []
    products = retrieval.get("products", [])
    guides = retrieval.get("guides", [])
    constraints = retrieval.get("constraints", {})
    stats = retrieval.get("catalog_stats") or {}

    if products:
        lines = ["=== SẢN PHẨM PHÙ HỢP TRONG DATABASE ==="]
        for p in products:
            stock_note = f"Còn {p.get('stock', 0)} sp" if p.get("stock", 0) > 0 else "Tạm hết hàng"
            sizes = p.get("sizes") or []
            variant_note = ", ".join(
                f"{s['label']}: {format_vnd(int(p['price']) + int(s.get('priceDelta', 0)))}"
                for s in sizes
            )
            lines.append(
                f"- {p['name']} (Mã {p['sku']}, giá gốc {format_vnd(p['price'])}, phiên bản: [{variant_note}], {stock_note}, {p['village']}): {p['shortDesc']}"
            )
        parts.append("\n".join(lines))
    else:
        if constraints.get("out_of_catalog"):
            parts.append(
                "=== SẢN PHẨM ===\nKhách đang hỏi sản phẩm ngoài danh mục thủ công tre nứa của Nếp Tre."
            )
        elif constraints.get("min_price") is not None or constraints.get("max_price") is not None:
            parts.append("=== SẢN PHẨM ===\n" + _format_budget_miss_message(constraints, stats))

    if guides:
        g_lines = ["=== KIẾN THỨC SẢN PHẨM VÀ CHÍNH SÁCH ==="]
        for g in guides:
            g_lines.append(f"[{g['title']}]\n{g['content']}")
        parts.append("\n".join(g_lines))

    if parts:
        return "\n\n".join(parts)

    count = stats.get("count", 0)
    min_p = format_vnd(stats.get("min_price", 0))
    max_p = format_vnd(stats.get("max_price", 0))
    return f"Hiện Nếp Tre có {count} sản phẩm thủ công tre nứa (giá từ {min_p} đến {max_p}). Bạn hãy nêu diện tích phòng, nhu cầu sử dụng hoặc ngân sách để được gợi ý cụ thể."


def _call_ollama_chat(base_url: str, model: str, messages: list[dict[str, str]]) -> str:
    url = f"{base_url.rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0.35, "num_predict": 320},
    }
    with httpx.Client(timeout=httpx.Timeout(15.0, connect=3.0)) as client:
        resp = client.post(url, json=payload)
        resp.raise_for_status()
        data = resp.json()
        content = (data.get("message") or {}).get("content", "").strip()
        if not content:
            raise ValueError("Empty Ollama response")
        return content


def _call_groq_chat(api_key: str, model: str, messages: list[dict[str, str]]) -> str:
    url = "https://api.groq.com/openai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.35,
        "max_tokens": 360,
    }
    with httpx.Client(timeout=httpx.Timeout(15.0, connect=4.0)) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        content = ((choices[0].get("message") or {}).get("content", "") if choices else "").strip()
        if not content:
            raise ValueError("Empty Groq response")
        return content


def compose_rag_only_reply(message: str, retrieval: dict[str, Any]) -> str:
    """Zero-dependency grounded Vietnamese advisor fallback that always succeeds."""
    products = retrieval.get("products", [])
    guides = retrieval.get("guides", [])
    constraints = retrieval.get("constraints", {})
    stats = retrieval.get("catalog_stats") or {}

    if constraints.get("out_of_catalog"):
        return (
            "Nếp Tre chuyên bán lẻ sản phẩm thủ công mỹ nghệ và gia dụng tre nứa (đèn tre, bình hoa, khay trà, đĩa treo tường, giỏ đan và đôn tre), "
            "hiện chưa kinh doanh mặt hàng bạn vừa hỏi. Nếu cần tìm sản phẩm tre nứa cho nhà ở, quán cà phê hoặc quà tặng, bạn cứ cho biết ngân sách và kích thước mong muốn."
        )

    if not products and (constraints.get("max_price") is not None or constraints.get("min_price") is not None):
        return _format_budget_miss_message(constraints, stats)

    sections: list[str] = []
    if products:
        intro = "Các sản phẩm phù hợp với nhu cầu của bạn tại Nếp Tre:"
        bullets = [
            f"- {p['name']} ({format_vnd(p['price'])}, {p['dimensions']}): {p['shortDesc']}"
            for p in products
        ]
        sections.append(intro + "\n" + "\n".join(bullets))

    if guides:
        top_guide = guides[0]
        text = top_guide["content"]
        excerpt = text if len(text) <= 340 else text[:340].rsplit(".", 1)[0] + "."
        prefix = "Thông tin tham khảo từ Nếp Tre" if products else f"Về {top_guide['title'].lower()}"
        sections.append(f"{prefix}: {excerpt}")

    if not sections:
        min_text = format_vnd(stats.get("min_price", 0)) if stats.get("min_price") else "từ 1.350.000₫"
        return (
            f"Nếp Tre hỗ trợ tra cứu sản phẩm tre nứa theo ngân sách (giá từ {min_text}), diện tích phòng, cách bảo quản chống ẩm mốc, đóng gói 3 lớp và Quỹ Đồng Hành Nếp Tre (trích 2% doanh thu). Bạn cần tìm loại sản phẩm nào?"
        )

    if products:
        sections.append("Bạn có thể bấm vào thẻ sản phẩm bên dưới để xem kích thước chi tiết hoặc thêm vào giỏ hàng.")

    return "\n\n".join(sections)


def generate_rag_reply(
    message: str,
    history: list[dict[str, str]],
    retrieval: dict[str, Any],
    settings_override: dict[str, str] | None = None,
) -> dict[str, str]:
    """Run Pluggable LLM Chain: Ollama (with 60s circuit breaker) -> Groq Free -> RAG-only."""
    settings = get_settings()
    override = settings_override or {}
    provider_pref = (override.get("llm_provider") or settings.LLM_PROVIDER or "auto").lower()
    ollama_url = (override.get("ollama_base_url") if "ollama_base_url" in override else settings.OLLAMA_BASE_URL).strip()
    ollama_model = settings.OLLAMA_CHAT_MODEL
    groq_key = settings.GROQ_API_KEY
    groq_model = settings.GROQ_MODEL

    context_block = build_context_block(retrieval)
    llm_messages: list[dict[str, str]] = [
        {"role": "system", "content": f"{SYSTEM_PROMPT}\n\n[NGỮ CẢNH RAG]\n{context_block}"}
    ]
    for turn in history[-6:]:
        llm_messages.append({"role": turn["role"], "content": turn["content"]})
    llm_messages.append({"role": "user", "content": message})

    # 1. Try Ollama Local / Cloudflare Tunnel
    if provider_pref in ("auto", "ollama") and ollama_url and not is_ollama_circuit_open():
        try:
            reply = _call_ollama_chat(ollama_url, ollama_model, llm_messages)
            return {"reply": reply, "provider_used": "ollama"}
        except Exception:
            trip_ollama_circuit()

    # 2. Try Groq Free (OpenAI-compatible) if configured
    if provider_pref in ("auto", "groq") and groq_key:
        try:
            reply = _call_groq_chat(groq_key, groq_model, llm_messages)
            return {"reply": reply, "provider_used": "groq"}
        except Exception:
            pass

    # 3. Always-available Smart RAG-only fallback
    return {
        "reply": compose_rag_only_reply(message, retrieval),
        "provider_used": "rag_only",
    }
