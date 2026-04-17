"""
Layer 0+1: Sửa lỗi STT + Làm giàu query + Phân loại intent
Mục tiêu: 1 LLM call duy nhất, < 400ms
"""
import json
import hashlib
import os
from pathlib import Path
from functools import lru_cache
from openai import AsyncOpenAI
from dotenv import load_dotenv
from config.settings import QUERY_MODEL, TEMPERATURE_QUERY, ENABLE_QUERY_CACHE, QUERY_CACHE_SIZE
from config.prompts import QUERY_PROCESSOR_PROMPT

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))

@lru_cache(maxsize=QUERY_CACHE_SIZE if ENABLE_QUERY_CACHE else 1)
def _cache_key(raw: str) -> str:
    return hashlib.md5(raw.strip().lower().encode()).hexdigest()

# Cache kết quả đã xử lý
_query_cache: dict = {}

async def process_query(raw_stt_text: str, model: str = QUERY_MODEL) -> dict:
    """
    Input: raw STT text (có thể sai chính tả)
    Output: {cleaned, enriched, subject, intent, needs_web, confidence}
    """
    # Check cache
    if ENABLE_QUERY_CACHE:
        cache_key = _cache_key(raw_stt_text)
        if cache_key in _query_cache:
            return _query_cache[cache_key]

    response = await client.chat.completions.create(
        model=model,
        temperature=TEMPERATURE_QUERY,
        response_format={"type": "json_object"},
        max_tokens=200,
        messages=[
            {"role": "system", "content": QUERY_PROCESSOR_PROMPT.format(raw_query=raw_stt_text)}
        ]
    )

    result = json.loads(response.choices[0].message.content)

    # Validate + defaults
    result.setdefault("cleaned", raw_stt_text)
    result.setdefault("enriched", raw_stt_text)
    result.setdefault("needs_web", False)
    result.setdefault("confidence", 0.5)
    result.setdefault("subject", "khac")
    result.setdefault("intent", "khac")

    # Deterministic guardrails: ngoài Ngữ văn thì luôn bật web.
    subject = str(result.get("subject", "khac")).strip().lower()
    if subject != "ngu_van":
        result["needs_web"] = True

    # Nếu intent là chuỗi đa nhãn, ép confidence về ngưỡng an toàn để router mở rộng tìm kiếm.
    if isinstance(result.get("intent"), str) and "|" in result["intent"]:
        try:
            conf = float(result.get("confidence", 0.5))
        except (TypeError, ValueError):
            conf = 0.5
        result["confidence"] = min(conf, 0.6)

    if ENABLE_QUERY_CACHE:
        _query_cache[cache_key] = result
        
    return result
