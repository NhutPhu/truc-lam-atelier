"""Grounded RAG reply generator with Ollama Local AI, Groq Free fallback, Circuit Breaker, and Dynamic RAG-only Composer."""
from __future__ import annotations

import time
from typing import Any

import httpx

from backend.config import get_settings

OLLAMA_COOLDOWN_SECONDS = 60.0
_ollama_open_until: float = 0.0

SYSTEM_PROMPT = """Bạn là chuyên viên tư vấn decor nội thất cao cấp của TRÚC LÂM Atelier (thương hiệu thủ công mỹ nghệ tre nứa đương đại Việt Nam).
QUY TẮC BẮT BUỘC (CHỐNG BỊA THÔNG TIN):
1. CHỈ được trích dẫn tên sản phẩm, giá bán, kích thước, chất liệu, mã ưu đãi và chính sách có trong khối [NGỮ CẢNH RAG] bên dưới.
2. Tuyệt đối KHÔNG bịa ra sản phẩm không có trong ngữ cảnh, KHÔNG tự ý giảm giá hoặc nói sai giá tiền.
3. Nếu khách hỏi mức ngân sách không có tác phẩm phù hợp (hoặc hỏi sản phẩm không kinh doanh như sofa/điện tử), hãy trả lời trung thực, lịch sự dựa trên khoảng giá thực tế trong [NGỮ CẢNH RAG].
4. Phong cách: ấm áp, tinh tế, súc tích khoảng 90–160 từ bằng tiếng Việt tự nhiên; nêu rõ lý do sản phẩm hợp với không gian/nhu cầu của khách và gợi ý thêm cách phối decor ngắn gọn."""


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
    cat_label = "trong dòng sản phẩm bạn yêu cầu" if cat_hints else "của TRÚC LÂM Atelier"

    if min_p is not None and max_p is not None:
        range_text = f"trong khoảng {format_vnd(min_p)} – {format_vnd(max_p)}"
    elif max_p is not None:
        range_text = f"dưới mức {format_vnd(max_p)}"
    elif min_p is not None:
        range_text = f"từ {format_vnd(min_p)} trở lên"
    else:
        range_text = "theo đúng điều kiện vừa nêu"

    cheapest = stats.get("cheapest") or []
    catalog_min = stats.get("min_price", 0)
    catalog_max = stats.get("max_price", 0)

    if cheapest:
        examples = " và ".join(f"{c['name']} ({format_vnd(c['price'])})" for c in cheapest)
        range_info = (
            f"Hiện bộ sưu tập {stats.get('count', 0)} tác phẩm có giá từ {format_vnd(catalog_min)} đến {format_vnd(catalog_max)} "
            f"(dễ tiếp cận nhất gồm {examples})."
        )
    else:
        range_info = "Bạn có thể xem toàn bộ bộ sưu tập trên trang Cửa hàng để chọn tác phẩm phù hợp nhất."

    return (
        f"Hiện các tác phẩm đan tay thủ công {cat_label} chưa có mẫu nào {range_text}. "
        f"{range_info} Bạn cũng có thể áp dụng mã TRUCLAM10 (giảm 10%) khi đặt hàng nhé!"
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
                "=== SẢN PHẨM ===\nKhách đang hỏi sản phẩm ngoài danh mục tre nứa decor của TRÚC LÂM Atelier."
            )
        elif constraints.get("min_price") is not None or constraints.get("max_price") is not None:
            parts.append("=== SẢN PHẨM ===\n" + _format_budget_miss_message(constraints, stats))

    if guides:
        g_lines = ["=== KIẾN THỨC DECOR & CHÍNH SÁCH ==="]
        for g in guides:
            g_lines.append(f"[{g['title']}]\n{g['content']}")
        parts.append("\n".join(g_lines))

    if parts:
        return "\n\n".join(parts)

    count = stats.get("count", 0)
    min_p = format_vnd(stats.get("min_price", 0))
    max_p = format_vnd(stats.get("max_price", 0))
    return f"Hiện TRÚC LÂM Atelier có {count} tác phẩm decor tre nứa thủ công (giá từ {min_p} đến {max_p}). Hãy hỏi thêm không gian phòng hoặc ngân sách để tư vấn chính xác."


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
            "TRÚC LÂM Atelier chuyên chế tác đồ decor thủ công cao cấp từ tre nứa (đèn điêu khắc, bình & tượng uốn tre, khay trà ghép đá, tranh đan nổi 3D và đôn/giỏ nội thất), "
            "hiện xưởng chưa kinh doanh dòng sản phẩm bạn vừa nêu. Nếu bạn cần tư vấn phối đèn tre hoặc đồ decor tạo điểm nhấn ấm áp cho không gian, cứ cho TRÚC LÂM biết diện tích phòng hoặc ngân sách nhé!"
        )

    if not products and (constraints.get("max_price") is not None or constraints.get("min_price") is not None):
        return _format_budget_miss_message(constraints, stats)

    sections: list[str] = []
    if products:
        intro = "Dựa trên nhu cầu của bạn, TRÚC LÂM Atelier gợi ý các tác phẩm phù hợp nhất:"
        bullets = [
            f"• {p['name']} ({format_vnd(p['price'])} · {p['dimensions']}): {p['shortDesc']}"
            for p in products
        ]
        sections.append(intro + "\n" + "\n".join(bullets))

    if guides:
        top_guide = guides[0]
        text = top_guide["content"]
        excerpt = text if len(text) <= 340 else text[:340].rsplit(".", 1)[0] + "."
        prefix = "Gợi ý chuyên môn từ xưởng" if products else f"Về {top_guide['title'].lower()}"
        sections.append(f"{prefix}: {excerpt}")

    if not sections:
        min_text = format_vnd(stats.get("min_price", 0)) if stats.get("min_price") else "từ 1 triệu"
        return (
            f"Xin chào bạn đến với TRÚC LÂM Atelier! Mình có thể giúp bạn tìm đèn tre điêu khắc theo diện tích phòng, gợi ý quà tân gia theo ngân sách (giá từ {min_text}), hoặc tư vấn cách bảo quản tre nứa và chính sách đóng kiện gỗ. Bạn đang muốn tìm decor cho góc nào của ngôi nhà?"
        )

    if products:
        sections.append("Bạn có thể bấm trực tiếp vào thẻ tác phẩm bên dưới để xem kích thước chi tiết hoặc thêm nhanh vào giỏ hàng.")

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
