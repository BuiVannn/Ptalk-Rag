"""
🚀 Realtime LLM Handler — File chính
Pipeline: STT → Query Processor → Router → RAG/Web → Streaming Answer

Latency target: 500ms–1.2s (first token)
"""
import asyncio
import time
from typing import AsyncIterator

from core.query_processor import process_query
from core.router import route_query
from core.answer_generator import generate_answer_stream, generate_answer_full
from tools.web_search import search_education

# Import retriever (đã preload models)
import sys; sys.path.insert(0, "Scripts")
from Scripts.retriever import retrieve

NOT_FOUND_REPLY = "Dạ, trong nội dung SGK hiện tại, mình chưa tìm thấy thông tin hoặc tác phẩm này. Bạn thử hỏi bài khác xem sao nhé."


def _is_not_found_reply(answer: str) -> bool:
    lower = answer.lower()
    markers = [
        "chưa tìm thấy thông tin hoặc tác phẩm",
        "không tìm thấy thông tin hoặc tác phẩm",
        "chưa tìm thấy thông tin",
        "không tìm thấy thông tin",
        "chưa lấy được nguồn web phù hợp",
        "chưa có nguồn web phù hợp",
        "nguồn web đáng tin cậy",
        "bạn thử hỏi bài khác",
    ]
    return any(m in lower for m in markers)


def _repair_false_not_found(answer: str, rag_context: list[dict]) -> str:
    if not rag_context:
        return answer

    if not _is_not_found_reply(answer):
        return answer

    first = rag_context[0]

    # Có tác phẩm cụ thể nhưng LLM vẫn từ chối -> xác nhận lại từ metadata RAG
    if first.get("ten_bai"):
        ten_bai = first.get("ten_bai")
        tac_gia = first.get("tac_gia")
        if tac_gia:
            return f"Dạ có. Trong dữ liệu SGK hiện tại có tác phẩm {ten_bai} của tác giả {tac_gia}."
        return f"Dạ có. Trong dữ liệu SGK hiện tại có tác phẩm {ten_bai}."

    # Có thông tin tác giả
    if first.get("ten_tac_gia"):
        ten_tac_gia = first.get("ten_tac_gia")
        works = first.get("cac_bai") or []
        work_names = [w.get("ten_bai") for w in works if w.get("ten_bai")]
        if work_names:
            return f"Dạ, trong dữ liệu hiện tại có thông tin tác giả {ten_tac_gia}. Các tác phẩm ghi nhận gồm: {', '.join(work_names[:10])}."
        return f"Dạ, trong dữ liệu hiện tại có thông tin tác giả {ten_tac_gia}, nhưng chưa có danh sách tác phẩm gắn với tác giả này."

    return answer


def _repair_by_mode(
    answer: str,
    rag_context: list[dict],
    web_context: list[dict],
    mode: str,
    intent: str | None = None,
) -> str:
    if mode == "SGK_STRICT":
        return _repair_false_not_found(answer, rag_context)

    # Không đọc/trích nguyên văn khi không có bằng chứng SGK xác thực.
    if not rag_context and intent in ("doc_van_ban", "trich_dan"):
        return (
            "Mình chưa có văn bản SGK lớp 9 đã xác thực để đọc nguyên văn chính xác. "
            "Nếu bạn muốn, mình có thể tóm tắt hoặc phân tích nội dung tác phẩm."
        )

    # Với web mode: nếu LLM vẫn trả lời kiểu "không tìm thấy", thử vá từ context web/RAG.
    if not _is_not_found_reply(answer):
        return answer

    repaired_rag = _repair_false_not_found(answer, rag_context)
    if repaired_rag != answer:
        return repaired_rag

    if web_context:
        top = web_context[0]
        tavily_answer = (top.get("tavily_answer") or "").strip()
        if tavily_answer:
            return f"Theo nguồn web tham khảo: {tavily_answer}"

        title = top.get("title", "Nguồn web")
        content = top.get("content", "").strip()
        preview = content[:220] + ("..." if len(content) > 220 else "")
        if preview:
            return f"Mình tìm được thông tin tham khảo từ web, theo {title}: {preview}"
        return f"Mình tìm được nguồn tham khảo từ web: {title}."

    return "Hiện tại mình chưa lấy được nguồn web phù hợp để trả lời chính xác. Bạn thử lại sau hoặc thêm từ khóa cụ thể hơn nhé."


def _build_metadata_pack(rag_intent: str | None, rag_context: list[dict]) -> dict | None:
    if not rag_context:
        return None

    first = rag_context[0]

    if rag_intent == "metadata_count":
        total = first.get("total_works") or first.get("total_van_ban")
        if total is not None:
            canonical = f"Sách giáo khoa lớp 9 trong dữ liệu hiện tại có tổng cộng {total} văn bản."
            return {
                "intent": "metadata_count",
                "canonical_answer": canonical,
                "must_include": {
                    "total": str(total),
                },
            }
        return None

    if rag_intent in ("work_meta_info", "hoan_canh_info"):
        ten_bai = first.get("ten_bai", "tác phẩm này")
        tac_gia = first.get("tac_gia")
        nam = first.get("nam_sang_tac")
        hoan_canh = first.get("hoan_canh")

        parts = []
        if nam:
            if tac_gia:
                parts.append(f"{ten_bai} của {tac_gia} được sáng tác vào năm {nam}.")
            else:
                parts.append(f"{ten_bai} được sáng tác vào năm {nam}.")
        elif tac_gia:
            parts.append(f"{ten_bai} là tác phẩm của {tac_gia}.")

        if hoan_canh:
            parts.append(f"Hoàn cảnh sáng tác: {hoan_canh}")

        if parts:
            must_include = {}
            if ten_bai and ten_bai != "tác phẩm này":
                must_include["ten_bai"] = str(ten_bai)
            if tac_gia:
                must_include["tac_gia"] = str(tac_gia)
            if nam:
                must_include["nam_sang_tac"] = str(nam)

            return {
                "intent": rag_intent,
                "canonical_answer": " ".join(parts),
                "must_include": must_include,
            }

    return None


def _attach_metadata_guardrail(rag_context: list[dict], metadata_pack: dict | None) -> list[dict]:
    if not metadata_pack:
        return rag_context

    guardrail_doc = {
        "source": "metadata_guardrail",
        "intent": metadata_pack.get("intent"),
        "canonical_answer": metadata_pack.get("canonical_answer"),
        "must_include": metadata_pack.get("must_include", {}),
    }
    return [guardrail_doc, *rag_context]


def _query_asks_for_year(query: str) -> bool:
    q = (query or "").lower()
    year_markers = (
        "năm nào",
        "năm bao nhiêu",
        "sáng tác năm",
        "ra đời năm",
        "khi nào",
        "thời gian sáng tác",
    )
    return any(marker in q for marker in year_markers)


def _contains_fact(answer: str, value: str | None) -> bool:
    if not value:
        return True
    return value.strip().lower() in answer.lower()


def _repair_metadata_drift(answer: str, metadata_pack: dict | None, query: str) -> str:
    if not metadata_pack:
        return answer

    canonical = metadata_pack.get("canonical_answer")
    if not canonical:
        return answer

    must_include = metadata_pack.get("must_include", {})
    intent = metadata_pack.get("intent")

    for key in ("ten_bai", "tac_gia"):
        required_value = must_include.get(key)
        if required_value and not _contains_fact(answer, required_value):
            return canonical

    if intent == "metadata_count":
        total = must_include.get("total")
        if total and not _contains_fact(answer, total):
            return canonical

    if _query_asks_for_year(query):
        nam = must_include.get("nam_sang_tac")
        if nam and not _contains_fact(answer, nam):
            return canonical

    return answer

class RealtimeLLMHandler:
    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        if self.verbose:
            print("🚀 Realtime LLM Handler initialized")

    async def process_stream(self, raw_stt_text: str) -> AsyncIterator[str]:
        """Main entry point — returns streaming tokens."""
        t0 = time.perf_counter()

        # Layer 0+1: Query Processor (1 LLM call)
        query_info = await process_query(raw_stt_text)
        t1 = time.perf_counter()
        if self.verbose:
            print(f"[L0+1] Query Processor: {(t1-t0)*1000:.0f}ms → {query_info}")

        # Layer 2: Router (instant)
        route = route_query(query_info)
        mode = route.get("mode", "SGK_STRICT")
        if self.verbose:
            print(f"[L2] Router: strategy={route['strategy']} | mode={mode}")

        # Layer 2a/2b: Fetch context (RAG and/or Web)
        rag_context = []
        rag_intent = None
        web_context = []

        tasks = []
        
        async def fetch_rag():
            # retrieve is synchronous but fast enough or can be run in executor if needed
            query_arg = query_info.get("cleaned", raw_stt_text)
            rag_result = retrieve(query=query_arg, semantic_query=route["rag_query"], verbose=self.verbose)
            return {
                "intent": rag_result.get("intent"),
                "results": rag_result.get("results", []),
            }
            
        async def fetch_web():
            return await search_education(
                route["web_query"],
                subject=query_info.get("subject", "ngu_van"),
                mode=mode,
                intent=query_info.get("intent"),
                confidence=query_info.get("confidence"),
            )

        if route["strategy"] in ("rag", "rag_web"):
            tasks.append(fetch_rag())
        if route["strategy"] in ("web", "rag_web"):
            tasks.append(fetch_web())
            
        results = await asyncio.gather(*tasks)
        
        # Merge results correctly based on what was requested
        idx = 0
        if route["strategy"] in ("rag", "rag_web"):
            rag_payload = results[idx] or {}
            rag_intent = rag_payload.get("intent")
            rag_context = rag_payload.get("results", [])
            idx += 1
        if route["strategy"] in ("web", "rag_web"):
            web_context = results[idx]

        # Nếu SGK strict không có dữ liệu, thử mở rộng sang web assist.
        if mode == "SGK_STRICT" and not rag_context:
            web_query = route.get("rag_query") or query_info.get("enriched", raw_stt_text)
            route["web_query"] = web_query
            mode = "WEB_ASSIST"
            route["mode"] = mode
            route["strategy"] = "rag_web"

            web_context = await search_education(
                web_query,
                subject=query_info.get("subject", "ngu_van"),
                mode="WEB_ASSIST",
                intent=query_info.get("intent"),
                confidence=query_info.get("confidence"),
            )
            if not web_context:
                web_context = await search_education(
                    web_query,
                    subject=query_info.get("subject", "ngu_van"),
                    mode="CROSS_DOMAIN",
                    intent=query_info.get("intent"),
                    confidence=query_info.get("confidence"),
                )
                if web_context:
                    mode = "CROSS_DOMAIN"
                    route["mode"] = mode

        t2 = time.perf_counter()
        if self.verbose:
            print(f"[L2] Context fetch: {(t2-t1)*1000:.0f}ms | RAG={len(rag_context)} | Web={len(web_context)}")

        use_query = query_info.get("cleaned", raw_stt_text)
        metadata_pack = _build_metadata_pack(rag_intent, rag_context)
        rag_context_for_answer = _attach_metadata_guardrail(rag_context, metadata_pack)

        # Layer 3: Streaming Answer
        # Với metadata có guardrail, dùng full-call để hậu kiểm fact trước khi trả cho người dùng.
        if metadata_pack:
            answer = await generate_answer_full(
                use_query,
                rag_context_for_answer,
                web_context,
                mode=mode,
            )
            answer = _repair_metadata_drift(answer, metadata_pack, use_query)
            answer = _repair_by_mode(
                answer,
                rag_context,
                web_context,
                mode,
                intent=query_info.get("intent"),
            )
            yield answer
            return

        async for token in generate_answer_stream(use_query, rag_context_for_answer, web_context, mode=mode):
            yield token

    async def process_full(self, raw_stt_text: str) -> dict:
        """Non-streaming version — returns complete result."""
        t0 = time.perf_counter()

        query_info = await process_query(raw_stt_text)
        route = route_query(query_info)
        mode = route.get("mode", "SGK_STRICT")

        rag_context, web_context = [], []
        rag_intent = None
        tasks = []

        async def fetch_rag():
            query_arg = query_info.get("cleaned", raw_stt_text)
            rag_result = retrieve(query=query_arg, semantic_query=route["rag_query"], verbose=self.verbose)
            return {
                "intent": rag_result.get("intent"),
                "results": rag_result.get("results", []),
            }
            
        async def fetch_web():
            return await search_education(
                route["web_query"],
                subject=query_info.get("subject", "ngu_van"),
                mode=mode,
                intent=query_info.get("intent"),
                confidence=query_info.get("confidence"),
            )

        if route["strategy"] in ("rag", "rag_web"):
            tasks.append(fetch_rag())
        if route["strategy"] in ("web", "rag_web"):
            tasks.append(fetch_web())

        results = await asyncio.gather(*tasks)
        
        idx = 0
        if route["strategy"] in ("rag", "rag_web"):
            rag_payload = results[idx] or {}
            rag_intent = rag_payload.get("intent")
            rag_context = rag_payload.get("results", [])
            idx += 1
        if route["strategy"] in ("web", "rag_web"):
            web_context = results[idx]

        # Nếu SGK strict không có dữ liệu, thử mở rộng sang web assist.
        if mode == "SGK_STRICT" and not rag_context:
            web_query = route.get("rag_query") or query_info.get("enriched", raw_stt_text)
            route["web_query"] = web_query
            mode = "WEB_ASSIST"
            route["mode"] = mode
            route["strategy"] = "rag_web"

            web_context = await search_education(
                web_query,
                subject=query_info.get("subject", "ngu_van"),
                mode="WEB_ASSIST",
                intent=query_info.get("intent"),
                confidence=query_info.get("confidence"),
            )
            if not web_context:
                web_context = await search_education(
                    web_query,
                    subject=query_info.get("subject", "ngu_van"),
                    mode="CROSS_DOMAIN",
                    intent=query_info.get("intent"),
                    confidence=query_info.get("confidence"),
                )
                if web_context:
                    mode = "CROSS_DOMAIN"
                    route["mode"] = mode

        use_query = query_info.get("cleaned", raw_stt_text)
        metadata_pack = _build_metadata_pack(rag_intent, rag_context)
        rag_context_for_answer = _attach_metadata_guardrail(rag_context, metadata_pack)

        answer = await generate_answer_full(
            use_query,
            rag_context_for_answer,
            web_context,
            mode=mode,
        )
        answer = _repair_metadata_drift(answer, metadata_pack, use_query)
        answer = _repair_by_mode(
            answer,
            rag_context,
            web_context,
            mode,
            intent=query_info.get("intent"),
        )

        return {
            "query_info": query_info,
            "route": route,
            "mode": mode,
            "rag_results": len(rag_context),
            "web_results": len(web_context),
            "answer": answer,
            "latency_ms": (time.perf_counter() - t0) * 1000
        }
