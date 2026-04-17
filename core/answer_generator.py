"""
Layer 3: Streaming Answer Generator
Dùng GPT-4o-mini với stream=True cho realtime response
"""
import asyncio
import json
import os
from pathlib import Path
from openai import AsyncOpenAI
from typing import AsyncIterator
from dotenv import load_dotenv
from config.settings import ANSWER_MODEL, MAX_CONTEXT_CHARS, TEMPERATURE_ANSWER
from config.prompts import (
    ANSWER_PROMPT_SGK,
    ANSWER_PROMPT_WEB_ASSIST,
    ANSWER_PROMPT_CROSS_DOMAIN,
)

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))

NO_CONTEXT_MARKER = "[NO_CONTEXT]"
NO_WEB_CONTEXT_MARKER = "[NO_WEB_CONTEXT]"


def _render_system_prompt(template: str, context: str, query: str) -> str:
    # Prompts may contain literal braces (e.g. "{}" in examples), so avoid str.format.
    return template.replace("{context}", context).replace("{query}", query)


def _summarize_author_works(works: list[dict] | None) -> str:
    if not works:
        return "Không có dữ liệu tác phẩm trong bộ dữ liệu hiện tại."
    names = [w.get("ten_bai", "") for w in works if w.get("ten_bai")]
    if not names:
        return "Không có dữ liệu tác phẩm trong bộ dữ liệu hiện tại."
    return ", ".join(names[:20])


def _build_rag_snippet(doc: dict) -> str:
    if doc.get("source") == "metadata_guardrail":
        must_include = doc.get("must_include") or {}
        must_lines = []
        for key, value in must_include.items():
            if value:
                must_lines.append(f"{key}: {value}")
        must_text = "\n".join(must_lines) if must_lines else "N/A"

        return (
            f"[RAG_META_GUARDRAIL]\n"
            f"Intent: {doc.get('intent', 'N/A')}\n"
            f"Canonical answer: {doc.get('canonical_answer', 'N/A')}\n"
            f"Must include facts:\n{must_text}\n"
            f"Rules: Keep all must-include facts exact; do not add facts outside this guardrail and metadata context."
        )

    # Metadata count answers
    if doc.get("source") == "metadata_count":
        return (
            f"[RAG_META_COUNT]\n"
            f"Phạm vi: {doc.get('scope', 'N/A')}\n"
            f"Tổng số tác phẩm: {doc.get('total_works', 'N/A')}\n"
            f"Tổng số văn bản: {doc.get('total_van_ban', 'N/A')}"
        )

    # Metadata facts for a specific work
    if doc.get("source") in ("work_meta_info", "hoan_canh_info"):
        return (
            f"[RAG_META]\n"
            f"Tên bài: {doc.get('ten_bai', 'N/A')}\n"
            f"Tác giả: {doc.get('tac_gia', 'N/A')}\n"
            f"Năm sáng tác: {doc.get('nam_sang_tac', 'N/A')}\n"
            f"Hoàn cảnh sáng tác: {doc.get('hoan_canh', 'N/A')}\n"
            f"Giai đoạn: {doc.get('giai_doan', 'N/A')}\n"
            f"Lớp/Tập/Bài: {doc.get('lop', 'N/A')}/{doc.get('tap', 'N/A')}/{doc.get('so_bai', 'N/A')}\n"
            f"Trang tham chiếu: {doc.get('page_ref', 'N/A')}"
        )

    # Exact/parent results: ưu tiên metadata + full_text
    if doc.get("full_text"):
        title = doc.get("ten_bai") or doc.get("work_id") or "N/A"
        author = doc.get("tac_gia") or doc.get("ten_tac_gia") or "N/A"
        return (
            f"[RAG_WORK]\n"
            f"Tên bài: {title}\n"
            f"Tác giả: {author}\n"
            f"Nội dung:\n{doc.get('full_text', '')}"
        )

    # Author info results from SQLite lookup
    if doc.get("ten_tac_gia") or doc.get("tieu_su") or doc.get("phong_cach"):
        return (
            f"[RAG_AUTHOR]\n"
            f"Tác giả: {doc.get('ten_tac_gia', 'N/A')}\n"
            f"Quê quán: {doc.get('que_quan', 'N/A')}\n"
            f"Phong cách: {doc.get('phong_cach', 'N/A')}\n"
            f"Tiểu sử: {doc.get('tieu_su', 'N/A')}\n"
            f"Các tác phẩm trong dữ liệu: {_summarize_author_works(doc.get('cac_bai'))}"
        )

    # Sparse semantic hits without full_text
    if doc.get("matched_chunk") or doc.get("ten_bai"):
        return (
            f"[RAG_CHUNK]\n"
            f"Tên bài: {doc.get('ten_bai', 'N/A')}\n"
            f"Tác giả: {doc.get('tac_gia', 'N/A')}\n"
            f"Đoạn liên quan:\n{doc.get('matched_chunk', '')}"
        )

    return f"[RAG_RAW] {json.dumps(doc, ensure_ascii=False)}"

async def generate_answer_stream(
    query: str,
    rag_context: list[dict],
    web_context: list[dict] | None = None,
    model: str = ANSWER_MODEL,
    mode: str = "SGK_STRICT",
) -> AsyncIterator[str]:
    """Yield tokens one-by-one for realtime streaming."""

    # Build context string (giới hạn MAX_CONTEXT_CHARS)
    context_parts = []
    char_count = 0

    for doc in rag_context:
        snippet = _build_rag_snippet(doc)
        if char_count + len(snippet) > MAX_CONTEXT_CHARS:
            remain = MAX_CONTEXT_CHARS - char_count
            if remain > 0:
                context_parts.append(snippet[:remain] + "...")
            break
        context_parts.append(snippet)
        char_count += len(snippet)

    if web_context:
        web_limit = 3 if mode == "CROSS_DOMAIN" else 2
        for item in web_context[:web_limit]:
            snippet = (
                f"[Web: {item.get('title', '')}]\n"
                f"URL: {item.get('url', '')}\n"
                f"Score: {item.get('score', 0)}\n"
                f"Nội dung: {item.get('content', '')[:600]}"
            )
            if char_count + len(snippet) > MAX_CONTEXT_CHARS:
                remain = MAX_CONTEXT_CHARS - char_count
                if remain > 0:
                    context_parts.append(snippet[:remain] + "...")
                break
            context_parts.append(snippet)
            char_count += len(snippet)

    if context_parts:
        context_str = "\n---\n".join(context_parts)
    else:
        context_str = NO_CONTEXT_MARKER if mode == "SGK_STRICT" else NO_WEB_CONTEXT_MARKER

    prompt_map = {
        "SGK_STRICT": ANSWER_PROMPT_SGK,
        "WEB_ASSIST": ANSWER_PROMPT_WEB_ASSIST,
        "CROSS_DOMAIN": ANSWER_PROMPT_CROSS_DOMAIN,
    }
    system_prompt = prompt_map.get(mode, ANSWER_PROMPT_SGK)

    stream = await client.chat.completions.create(
        model=model,
        temperature=TEMPERATURE_ANSWER,
        max_tokens=1500,
        stream=True,
        messages=[
            {"role": "system", "content": _render_system_prompt(
                system_prompt, context_str, query
            )},
            {"role": "user", "content": query}
        ]
    )

    async for chunk in stream:
        if chunk.choices and chunk.choices[0].delta:
            delta = chunk.choices[0].delta
            if delta.content:
                yield delta.content


async def generate_answer_full(
    query: str,
    rag_context: list[dict],
    web_context: list[dict] | None = None,
    model: str = ANSWER_MODEL,
    mode: str = "SGK_STRICT",
) -> str:
    """Non-streaming version for testing."""
    tokens = []
    async for token in generate_answer_stream(query, rag_context, web_context, model, mode):
        tokens.append(token)
    return "".join(tokens)
