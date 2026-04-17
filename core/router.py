"""
Layer 2: Router — Pure Python, 0ms latency
Quyết định: RAG only | Web only | RAG + Web parallel
"""

def route_query(query_info: dict) -> dict:
    """
    Input: output từ query_processor
    Output: {
      "strategy": "rag"|"web"|"rag_web",
      "mode": "SGK_STRICT"|"WEB_ASSIST"|"CROSS_DOMAIN",
      "rag_query": ...,
      "web_query": ...
    }
    """
    needs_web = query_info.get("needs_web", False)
    subject = query_info.get("subject", "ngu_van")
    confidence = query_info.get("confidence", 0.5)

    # Luồng chính: SGK Ngữ văn có độ chắc chắn cao -> RAG strict
    if subject == "ngu_van" and not needs_web and confidence >= 0.5:
        return {
            "strategy": "rag",
            "mode": "SGK_STRICT",
            "rag_query": query_info["enriched"],
            "web_query": None
        }

    # Ngữ văn nhưng ngoài SGK hoặc cần mở rộng -> hybrid
    if subject == "ngu_van" and needs_web:
        return {
            "strategy": "rag_web",
            "mode": "WEB_ASSIST",
            "rag_query": query_info["enriched"],
            "web_query": query_info["enriched"]
        }

    # Ngoài Ngữ văn -> ưu tiên web theo mode đa miền
    if subject != "ngu_van":
        return {
            "strategy": "web",
            "mode": "CROSS_DOMAIN",
            "rag_query": None,
            "web_query": query_info["enriched"]
        }

    # Fallback cho câu mơ hồ: thử cả RAG + Web với mode hỗ trợ
    if confidence < 0.5:
        return {
            "strategy": "rag_web",
            "mode": "WEB_ASSIST",
            "rag_query": query_info["enriched"],
            "web_query": query_info["enriched"]
        }

    return {
        "strategy": "rag",
        "mode": "SGK_STRICT",
        "rag_query": query_info["enriched"],
        "web_query": None
    }
