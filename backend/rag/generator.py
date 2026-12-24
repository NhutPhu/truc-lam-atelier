"""Grounded RAG reply generator with Ollama Local AI, Groq Free fallback, Circuit Breaker, and Smart RAG-only Composer."""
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
3. Nếu khách hỏi mức ngân sách thấp hơn toàn bộ sản phẩm trong xưởng (hoặc hỏi sản phẩm không kinh doanh như sofa/điện tử), hãy trả lời trung thực, lịch sự và gợi ý hướng phù hợp nhất (ví dụ sản phẩm có giá thấp nhất từ 1.350.000₫).
4. Phong cách: ấm áp, tinh tế, súc tích khoảng 90–160 từ bằng tiếng Việt tự nhiên; nêu rõ lý do sản phẩm hợp với không gian/nhu cầu của khách và gợi ý thêm cách phối decor ngắn gọn."""


def reset_circuit_breaker() -> None:
    global _ollama_open_until
    _ollama_open_until = 0.0


def is_ollama_circuit_open() -> bool:
    return time.monotonic() < _ollama_open_until


def _trip_ollama_circuit() -> None:
    global _ollama_open_until
    _ollama_open_until = time.monotonic() + OLLAMA_COOLDOWN_SECONDS


def format_vnd(amount: int) -> str:
    return f"{int(amount):,}".replace(",", ".") + "₫"


def build_context_block(retrieval: dict[str, Any]) -> str:
    parts: list[str] = []
    products = retrieval.get("products", [])
    guides = retrieval.get("guides", [])
    constraints = retrieval.get("constraints", {})

    if products:
        lines = ["=== SẢN PHẨM PHÙ HỢP TRONG DATABASE ==="]
        for p in products:
            stock_note = f"Còn {p.get('stock', 0)} sp" if p.get("stock", 0) > 0 else "Tạm hết hàng"
            lines.append(
                f"- {p['name']} (Mã {p['sku']}, giá gốc {format_vnd(p['price'])}, kích thước {p['dimensions']}, {stock_note}, {p['village']}): {p['shortDesc']}"
            )
        parts.append("\n".join(lines))
    else:
        max_p = constraints.get("max_price")
        if max_p is not None:
            parts.append(
                f"=== SẢN PHẨM ===\nKhông có sản phẩm nào trong xưởng có giá <= {format_vnd(max_p)}. (Sản phẩm giá thấp nhất của TRÚC LÂM Atelier là Giỏ An Nhiên 1.350.000₫)."
            )
        elif constraints.get("out_of_catalog"):
            parts.append(
                "=== SẢN PHẨM ===\nKhách đang hỏi sản phẩm ngoài danh mục tre nứa decor của TRÚC LÂM Atelier."
            )

    if guides:
        g_lines = ["=== KIẾN THỨC DECOR & CHÍNH SÁCH ==="]
        for g in guides:
            g_lines.append(f"[{g['title']}]\n{g['content']}")
        parts.append("\n".join(g_lines))

    return "\n\n".join(parts) or "Không có ngữ cảnh bổ sung; hãy giới thiệu khách xem trọn bộ 12 tác phẩm decor tre nứa của TRÚC LÂM Atelier (giá từ 1.350.000₫ đến 5.400.000₫)."


def _call_ollama_chat(base_url: str, model: str, messages: list[dict[str, str]]) -> str:
    url = f"{base_url.rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0.35, "num_predict": 320},
    }
    with httpx.Client(timeout=httpx.Timeout(25.0, connect=3.0)) as client:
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

    if constraints.get("out_of_catalog"):
        return (
            "TRÚC LÂM Atelier chuyên chế tác đồ decor thủ công cao cấp từ tre nứa (đèn điêu khắc, bình & tượng uốn tre, khay trà ghép đá, tranh đan nổi 3D và đôn/giỏ nội thất), "
            "hiện xưởng chưa kinh doanh dòng sản phẩm bạn vừa nêu. Nếu bạn cần tư vấn phối đèn tre hoặc đồ decor tạo điểm nhấn ấm áp cho không gian, cứ cho TRÚC LÂM biết diện tích phòng hoặc ngân sách nhé!"
        )

    if not products and constraints.get("max_price") is not None:
        return (
            f"Hiện các tác phẩm đan tay thủ công của TRÚC LÂM Atelier chưa có mẫu nào dưới mức {format_vnd(constraints['max_price'])}. "
            "Các tác phẩm có mức giá dễ tiếp cận nhất của xưởng bắt đầu từ 1.350.000₫ (Giỏ Đựng Chăn Gối An Nhiên) và 1.450.000₫ (Khay Trà Tre Hun Ghép Đá Tĩnh Tâm). "
            "Bạn cũng có thể nhập mã TRUCLAM10 để giảm 10% khi đặt hàng nhé!"
        )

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
        # Extract concise relevant excerpt (first ~320 chars ending on sentence boundary)
        text = top_guide["content"]
        excerpt = text if len(text) <= 340 else text[:340].rsplit(".", 1)[0] + "."
        prefix = "Gợi ý chuyên môn từ xưởng" if products else f"Về {top_guide['title'].lower()}"
        sections.append(f"{prefix}: {excerpt}")

    if not sections:
        return (
            "Xin chào bạn đến với TRÚC LÂM Atelier! Mình có thể giúp bạn tìm đèn tre điêu khắc theo diện tích phòng, gợi ý quà tân gia theo ngân sách (từ 1.350.000₫), hoặc tư vấn cách bảo quản tre nứa và chính sách đóng kiện gỗ. Bạn đang muốn tìm tác phẩm cho không gian nào?"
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
            _trip_ollama_circuit()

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
