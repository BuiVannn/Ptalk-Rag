"""
Web Search Tool — Tavily API
Tìm kiến thức từ các trang giáo dục uy tín
Latency target: 150-300ms
"""
import asyncio
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse
from tavily import AsyncTavilyClient
from dotenv import load_dotenv
from config.settings import (
    TAVILY_SEARCH_DEPTH,
    WEB_SEARCH_MAX_RESULTS,
    WEB_SEARCH_MAX_RESULTS_COMPLEX,
    WEB_SEARCH_MIN_SCORE,
    WEB_SEARCH_TIMEOUT_SEC,
    WEB_SEARCH_RETRY_COUNT,
    WEB_SEARCH_RETRY_BACKOFF_SEC,
    WEB_SEARCH_CONTENT_MAX_CHARS,
    WEB_SEARCH_LOG_FILE,
    WEB_SEARCH_EDU_PREFIX,
    WEB_SEARCH_EDU_DOMAINS_TIER1,
    WEB_SEARCH_EDU_DOMAINS_TIER2,
    WEB_SEARCH_EDU_USE_TIER2_ON_FAIL,
    WEB_SEARCH_EDU_DOMAINS,
    WEB_SEARCH_GENERAL_DOMAINS,
    WEB_SEARCH_GENERAL_USE_DOMAIN_FILTER,
)

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

TAVILY_KEY = os.getenv("TAVILY_API_KEY")
_client = AsyncTavilyClient(api_key=TAVILY_KEY) if TAVILY_KEY else None


def _append_log(record: dict) -> None:
    if not WEB_SEARCH_LOG_FILE:
        return
    try:
        log_path = Path(WEB_SEARCH_LOG_FILE)
        if not log_path.is_absolute():
            log_path = Path(__file__).resolve().parents[1] / log_path
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        # Logging errors must never break retrieval.
        pass


def _normalize_subject(subject: str) -> str:
    return (subject or "khac").strip().lower()


def _extract_domain(url: str) -> str:
    if not url:
        return ""
    parsed = urlparse(url)
    return parsed.netloc.lower().replace("www.", "")


def _is_complex_query(query: str, intent: str | None, confidence: float | None) -> bool:
    q = (query or "").lower()
    intent_value = (intent or "").lower()
    hard_keywords = [
        "giải thích",
        "phân tích",
        "so sánh",
        "vì sao",
        "như thế nào",
        "chứng minh",
        "trình bày",
        "nêu ý nghĩa",
        "tóm tắt",
    ]
    if any(k in q for k in hard_keywords):
        return True
    if "|" in intent_value:
        return True
    try:
        if confidence is not None and float(confidence) < 0.6:
            return True
    except (TypeError, ValueError):
        pass
    return len(q) > 80


def _query_hints(query: str, intent: str | None) -> str:
    q = (query or "").lower()
    intent_value = (intent or "").lower()
    if "đọc" in q or "trích" in q or "doc_van_ban" in intent_value:
        return "toàn văn"
    if "khái niệm" in q or "là gì" in q or "khai_niem" in intent_value:
        return "định nghĩa lý thuyết"
    if "giải" in q or "bài tập" in q:
        return "giải bài tập"
    if "tóm tắt" in q or "phan_tich" in intent_value:
        return "tóm tắt phân tích"
    return ""


def _query_keywords(query: str) -> list[str]:
    stop_words = {
        "lớp",
        "sgk",
        "chan",
        "troi",
        "sang",
        "tao",
        "cho",
        "voi",
        "nào",
        "nhỉ",
        "giup",
        "giúp",
        "mình",
        "toi",
        "tôi",
        "the",
        "thế",
        "nao",
        "nào",
    }
    tokens = re.findall(r"[\wÀ-ỹ]+", (query or "").lower())
    tokens = [t for t in tokens if len(t) >= 3 and t not in stop_words]
    seen = set()
    uniq = []
    for token in tokens:
        if token not in seen:
            seen.add(token)
            uniq.append(token)
    return uniq[:8]


def _clean_content(text: str) -> str:
    cleaned = (text or "").replace("\r", " ")
    noise_patterns = [
        r"(?i)đăng\s*nhập",
        r"(?i)quảng\s*cáo",
        r"(?i)bình\s*luận",
        r"(?i)bài\s*viết\s*liên\s*quan",
        r"(?i)xem\s*thêm",
        r"(?i)cookie",
    ]
    for pattern in noise_patterns:
        cleaned = re.sub(pattern, " ", cleaned)

    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:WEB_SEARCH_CONTENT_MAX_CHARS]


def _deduplicate_results(results: list[dict]) -> list[dict]:
    seen = set()
    deduped = []
    for item in results:
        url = item.get("url", "")
        title = (item.get("title", "") or "").strip().lower()
        domain = _extract_domain(url)
        key = (url.rstrip("/"), title[:120], domain)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def _filter_rank_results(
    results: list[dict],
    allowed_domains: list[str] | None,
    required_terms: list[str] | None,
) -> list[dict]:
    allow = {d.lower() for d in (allowed_domains or [])}
    filtered = []
    for r in results:
        score = r.get("score", 0) or 0
        try:
            score = float(score)
        except (TypeError, ValueError):
            score = 0
        if score < WEB_SEARCH_MIN_SCORE:
            continue

        url = r.get("url", "")
        domain = _extract_domain(url)
        if allow and domain not in allow:
            continue

        content = _clean_content(r.get("content", ""))
        if not content:
            continue

        if required_terms:
            haystack = f"{(r.get('title', '') or '').lower()} {content.lower()}"
            if not any(term in haystack for term in required_terms):
                continue

        filtered.append({
            "title": (r.get("title", "") or "").strip(),
            "url": url,
            "content": content,
            "score": score,
            "domain": domain,
        })

    filtered = _deduplicate_results(filtered)
    filtered.sort(key=lambda x: x.get("score", 0), reverse=True)
    return filtered


async def _search_with_retry(payload: dict) -> dict:
    last_error = None
    for attempt in range(WEB_SEARCH_RETRY_COUNT + 1):
        try:
            return await asyncio.wait_for(_client.search(**payload), timeout=WEB_SEARCH_TIMEOUT_SEC)
        except Exception as e:
            last_error = e
            if attempt < WEB_SEARCH_RETRY_COUNT:
                await asyncio.sleep(WEB_SEARCH_RETRY_BACKOFF_SEC * (2 ** attempt))
    raise last_error


def _build_search_options(
    query: str,
    subject: str,
    mode: str,
    intent: str | None,
    use_tier2: bool,
) -> tuple[str, list[str] | None]:
    subject = _normalize_subject(subject)
    hint = _query_hints(query, intent)

    if mode == "CROSS_DOMAIN":
        subject_hint = ""
        if subject and subject not in ("khac", "ngu_van"):
            subject_hint = f"{subject.replace('_', ' ')} lớp 9 "
        search_query = f"{subject_hint}{query}".strip()
        include_domains = WEB_SEARCH_GENERAL_DOMAINS if WEB_SEARCH_GENERAL_USE_DOMAIN_FILTER else None
        return search_query, include_domains

    # WEB_ASSIST mặc định dùng policy giáo dục
    subject_hint = "ngữ văn 9 "
    if subject and subject != "ngu_van" and subject != "khac":
        subject_hint = f"{subject.replace('_', ' ')} "
    if subject == "khac":
        subject_hint = "lớp 9 "
    suffix_hint = f" {hint}" if hint else ""
    search_query = f"{WEB_SEARCH_EDU_PREFIX} {subject_hint}{query}{suffix_hint}".strip()

    domains = list(WEB_SEARCH_EDU_DOMAINS_TIER1 or WEB_SEARCH_EDU_DOMAINS)
    if use_tier2 and WEB_SEARCH_EDU_USE_TIER2_ON_FAIL:
        domains.extend(WEB_SEARCH_EDU_DOMAINS_TIER2)
    return search_query, domains

async def search_education(
    query: str,
    max_results: int = WEB_SEARCH_MAX_RESULTS,
    search_depth: str = TAVILY_SEARCH_DEPTH,
    subject: str = "ngu_van",
    mode: str = "WEB_ASSIST",
    intent: str | None = None,
    confidence: float | None = None,
) -> list[dict]:
    """
    Tìm kiếm nội dung giáo dục từ các trang uy tín.
    Returns: [{"title": ..., "url": ..., "content": ..., "score": ...}]
    """
    if not _client:
        print("[WebSearch] TAVILY_API_KEY is missing. Skipping web search.")
        return []

    is_complex = _is_complex_query(query=query, intent=intent, confidence=confidence)
    effective_max_results = max_results
    if max_results == WEB_SEARCH_MAX_RESULTS and is_complex:
        effective_max_results = WEB_SEARCH_MAX_RESULTS_COMPLEX

    required_terms = _query_keywords(query)

    async def run_once(
        use_tier2: bool,
        depth: str,
    ) -> tuple[list[dict], str, list[str] | None]:
        search_query, include_domains = _build_search_options(
            query=query,
            subject=subject,
            mode=mode,
            intent=intent,
            use_tier2=use_tier2,
        )
        payload = {
            "query": search_query,
            "search_depth": depth,
            "max_results": effective_max_results,
            "include_answer": True,
            "topic": "general",
        }
        if include_domains:
            payload["include_domains"] = include_domains

        t0 = time.perf_counter()
        response = await _search_with_retry(payload)
        latency_ms = (time.perf_counter() - t0) * 1000
        raw_results = response.get("results", []) or []
        ranked = _filter_rank_results(raw_results, include_domains, required_terms)
        answer_hint = (response.get("answer") or "").strip()
        if answer_hint and ranked:
            ranked[0]["tavily_answer"] = answer_hint
        for item in ranked:
            item["search_depth"] = depth
            item["search_mode"] = mode
            item["search_query"] = search_query
        _append_log(
            {
                "type": "web_search",
                "mode": mode,
                "subject": subject,
                "query": query,
                "intent": intent,
                "confidence": confidence,
                "search_query": search_query,
                "search_depth": depth,
                "use_tier2": use_tier2,
                "include_domains": include_domains,
                "raw_result_count": len(raw_results),
                "filtered_result_count": len(ranked),
                "top_domains": [x.get("domain") for x in ranked[:3]],
                "latency_ms": round(latency_ms, 2),
            }
        )
        return ranked, search_query, include_domains

    try:
        # Pass 1: basic + tier1
        ranked, search_query, include_domains = await run_once(use_tier2=False, depth=search_depth)

        # Pass 2: mở rộng tier2 nếu mode học thuật chưa đủ context
        if mode == "WEB_ASSIST" and len(ranked) < 2 and WEB_SEARCH_EDU_USE_TIER2_ON_FAIL:
            tier2_ranked, search_query, include_domains = await run_once(use_tier2=True, depth=search_depth)
            if len(tier2_ranked) > len(ranked):
                ranked = tier2_ranked

        # Pass 3: nâng depth lên advanced khi chưa đủ kết quả
        if search_depth == "basic" and len(ranked) < 2:
            adv_ranked, search_query, include_domains = await run_once(
                use_tier2=(mode == "WEB_ASSIST" and WEB_SEARCH_EDU_USE_TIER2_ON_FAIL),
                depth="advanced",
            )
            if len(adv_ranked) > len(ranked):
                ranked = adv_ranked

        if not ranked:
            print(
                f"[WebSearch] no results | mode={mode} | subject={subject} | query='{query}' | search='{search_query}'"
            )
        else:
            print(
                f"[WebSearch] ok | mode={mode} | depth={ranked[0].get('search_depth')} | results={len(ranked)}"
            )
        return ranked
    except Exception as e:
        print(f"[WebSearch] Error: {e}")
        return []
