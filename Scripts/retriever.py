import json
import sqlite3
import re
from pathlib import Path
from sentence_transformers import SentenceTransformer, CrossEncoder
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchValue, MatchAny
import atexit

# ── Config ───────────────────────────────────────────────────
DB_PATH = "sgk.db"
CHUNKS_DIR = "chunks"
COLLECTION = "sgk_ngu_van_l2"
AUTHORS_META_PATH = Path("metadata") / "authors.json"

EMBED_MODEL = "BAAI/bge-m3"           # Khuyến nghị dùng cái này cho lớp 9
RERANK_MODEL = "BAAI/bge-reranker-v2-m3"

TOP_K_SEARCH = 40
TOP_K_FINAL = 5

QDRANT_PATH = "./qdrant_data"

# ── Lazy assets ───────────────────────────────────────────────
embed_model = None
rerank_model = None
qdrant = None
_qdrant_unavailable_reason = None


def _ensure_models_loaded() -> bool:
    global embed_model, rerank_model
    if embed_model is not None and rerank_model is not None:
        return True

    print("🔄 Loading embedding/rerank models...")
    embed_model = SentenceTransformer(
        EMBED_MODEL,
        device="mps",
        trust_remote_code=True,
    )
    rerank_model = CrossEncoder(RERANK_MODEL)
    return True


def _ensure_qdrant_loaded() -> bool:
    global qdrant, _qdrant_unavailable_reason
    if qdrant is not None:
        return True
    if _qdrant_unavailable_reason is not None:
        return False

    try:
        qdrant = QdrantClient(path=QDRANT_PATH, timeout=60)
        atexit.register(qdrant.close)
        return True
    except Exception as e:
        _qdrant_unavailable_reason = str(e)
        print(f"[Retriever] Qdrant unavailable: {_qdrant_unavailable_reason}")
        return False


# Parent store & metadata
_parents_raw = json.load(open(f"{CHUNKS_DIR}/level1_parent.json", encoding="utf-8"))
PARENT_STORE = {p["chunk_id"]: p["content"] for p in _parents_raw}

WORKS_META = {
    p["chunk_id"].replace("_L1", ""): p.get("metadata", {})
    for p in _parents_raw
}

# Cache SQLite (tránh reconnect nhiều lần)
_conn = sqlite3.connect(DB_PATH)

WORKS_COLUMNS = [
    "id",
    "ten_bai",
    "tac_gia",
    "author_id",
    "the_loai",
    "nam_sang_tac",
    "hoan_canh",
    "chu_de",
    "giai_doan",
    "lop",
    "tap",
    "so_bai",
    "page_ref",
    "full_text",
    "raw_file",
]

_works_rows = _conn.execute("""
    SELECT id, ten_bai, tac_gia, author_id, the_loai, nam_sang_tac, hoan_canh,
           chu_de, giai_doan, lop, tap, so_bai, page_ref, full_text, raw_file
    FROM works
""").fetchall()

WORKS_DICT = {
    row[0]: dict(zip(WORKS_COLUMNS, row))
    for row in _works_rows
}

AUTHORS_DICT = {row[0]: row for row in _conn.execute("SELECT * FROM authors").fetchall()}

_conn.close()

# Metadata authors.json (chứa cac_bai_trong_sgk)
if AUTHORS_META_PATH.exists():
    _authors_meta_raw = json.load(open(AUTHORS_META_PATH, encoding="utf-8"))
else:
    _authors_meta_raw = []

AUTHORS_META = {
    a.get("author_id"): a
    for a in _authors_meta_raw
    if a.get("author_id")
}

# Index tên tác giả gộp từ SQLite + metadata JSON
AUTHOR_NAME_MAP = {}
for author_id, row in AUTHORS_DICT.items():
    AUTHOR_NAME_MAP[author_id] = row[1]
for author_id, a_meta in AUTHORS_META.items():
    AUTHOR_NAME_MAP.setdefault(author_id, a_meta.get("ten_tac_gia", ""))


def _title_aliases(title: str) -> set[str]:
    aliases = set()
    import string
    translator = str.maketrans(string.punctuation, ' ' * len(string.punctuation))
    t = ' '.join((title or "").lower().translate(translator).split())
    if not t:
        return aliases
    aliases.add(t)

    # Bỏ một số từ đệm để bắt biến thể query thiếu từ nối.
    for token in ["cua", "của", "bai", "bài", "van ban", "văn bản", "doan trich", "đoạn trích"]:
        t = re.sub(rf"\b{re.escape(token)}\b", " ", t)
    t = " ".join(t.split())
    if t:
        aliases.add(t)
    return aliases


WORK_TITLE_ALIASES = {
    work_id: _title_aliases(work_data.get("ten_bai", ""))
    for work_id, work_data in WORKS_DICT.items()
}

print("✅ Retriever SGK lớp 9 sẵn sàng (metadata mode)!\n")


# ════════════════════════════════════════════════════════════
# LAYER 0 — INTENT DETECTION (ĐÃ SỬA)
# ════════════════════════════════════════════════════════════
def normalize_text(text: str) -> str:
    # Remove punctuation and extra spaces
    import string
    # We replace punctuation with space to not merge words (e.g. 'Sơn Tinh, Thuỷ Tinh' -> 'Sơn Tinh Thuỷ Tinh')
    translator = str.maketrans(string.punctuation, ' ' * len(string.punctuation))
    return ' '.join(text.lower().translate(translator).split())

EXACT_KEYWORDS = [
    "đọc", "đọc bài", "cho tôi xem", "toàn bài", "chép lại", "toàn bộ bài", 
    "trích", "một đoạn", "1 đoạn", "1 câu", "một câu", "tác giả", "ai viết", 
    "sáng tác", "của ai", "biết bài", "nói về", "giới thiệu", "thông tin về", 
    "tóm tắt", "nội dung", "chi tiết", "dạy bài", "hướng dẫn", "bài này", 
    "về bài", "biệt tác phẩm", "xem tác phẩm", "kể về", "kể lại", "chia sẻ", 
    "phân tích", "thuyết minh", "có bài", "bài thơ", "văn bản", "đoạn trích", 
    "cho em xem", "có biết", "nhớ bài", "đọc thử", "chép thử", "kể thử", 
    "tìm bài", "soạn bài", "đưa tôi", "cho cô", "đọc cô", "đọc thầy", 
    "ôn tập", "giảng bài", "hỏi về", "nói cho tôi", "tra cứu", "tìm hiểu", 
    "cho mình hỏi", "thử đọc", "tìm tác phẩm", "bạn có biết", "toàn văn", 
    "giảng giải", "mô tả", "bình giảng", "nêu nội dung", "xem văn bản", 
    "đọc truyện", "đọc thơ", "bài gì", "thuộc bài", "nhớ tác phẩm", "chép ra", 
    "đọc đoạn", "chép đoạn", "đánh giá bài", "cảm nhận", "phát biểu", 
    "dàn ý", "sơ đồ", "ý nghĩa", "nghe qua", "từng đọc", "nhắc đến", 
    "có tác phẩm", "có truyện", "có nghe", "bài nào nói", "bạn cho tôi", 
    "cho em xin", "cho mình xem", "gửi bài", "gửi tác phẩm"
]

AUTHOR_KEYWORDS = [
    "tiểu sử", "phong cách", "quê quán", "quê ở đâu", "năm sinh", 
    "sinh năm", "mất năm", "có bài nào", "tác phẩm nào", "bài gì", 
    "viết bài", "viết cái gì", "tác phẩm gì", "những bài", "các bài", 
    "những sáng tác", "tác gia", "nhà văn", "nhà thơ", "ông ấy", "bà ấy", 
    "ông này", "này sáng tác", "sáng tác gì", "những tác phẩm", "liệt kê", 
    "điểm qua", "sách nào", "đã viết", "thơ nào", "truyện nào", "có những", 
    "đóng góp", "tóm tắt", "cuộc đời", "tiểu thuyết", "hướng dẫn về", 
    "nghe về", "đọc về", "giới thiệu về", "ai đấy", "người nào", 
    "sống ở đâu", "quê hương", "sinh ra ở", "thời kỳ", "bút danh", 
    "về tác giả", "của ai", "thời đại", "thế kỷ", "năm bao nhiêu", 
    "giai đoạn", "hoàn cảnh", "bối cảnh", "học vấn", "nghề nghiệp", 
    "viết tiểu sử", "đoạn văn tả", "mô tả tác giả", "tên gọi", "tên thật", 
    "nổi tiếng", "thành tựu", "đặc điểm", "thể loại", "bài thơ nào", 
    "văn bản nào", "những bài thơ", "những truyện", "tác phẩm của", 
    "viết những gì", "từng viết", "sách của", "kể tên", "hãy kể", 
    "liệt kê", "có truyện", "từng làm", "thông tin về", "vài nét về"
]

def detect_intent(query: str) -> dict:
    q_lower = query.lower()
    q_norm = normalize_text(query)
    
    result = {"intent": "semantic_search", "work_ids": [], "author_id": None, "filters": {}}

    for work_id, aliases in WORK_TITLE_ALIASES.items():
        matched = False
        for alias in aliases:
            if alias and re.search(r'\b' + re.escape(alias) + r'\b', q_norm):
                matched = True
                break
        if matched:
            result["work_ids"].append(work_id)

    for author_id, author_name in AUTHOR_NAME_MAP.items():
        if not author_name:
            continue
        a_norm = normalize_text(author_name)
        if re.search(r'\b' + re.escape(a_norm) + r'\b', q_norm):
            result["author_id"] = author_id
            break

    # Phân loại intent cẩn thận hơn bằng Regex Word Boundary
    is_exact = False
    is_hoan_canh = False
    if result["work_ids"]:
        exact_pattern = r'\b(' + '|'.join(EXACT_KEYWORDS) + r')\b'
        if re.search(exact_pattern, q_lower):
            is_exact = True
            
        hc_pattern = r'\b(hoàn cảnh|hoàn cảnh sáng tác|sáng tác năm|ra đời|hoàn cảnh ra đời)\b'
        if re.search(hc_pattern, q_lower):
            is_hoan_canh = True
            
    is_author = False
    if result["author_id"] and not result["work_ids"]:
        author_pattern = r'\b(' + '|'.join(AUTHOR_KEYWORDS) + r')\b'
        if re.search(author_pattern, q_lower):
            is_author = True

    is_metadata = False
    if not result["work_ids"] and not result["author_id"]:
        meta_pattern = r'\b(liệt kê|những tác phẩm|các tác phẩm|những bài thơ|những văn bản|các bài|bao nhiêu văn bản|bao nhiêu tác phẩm|bao nhiêu bài)\b'
        if re.search(meta_pattern, q_lower):
            is_metadata = True

    is_metadata_count = False
    count_pattern = r'\b(bao nhiêu|mấy|tổng số)\b.*\b(văn bản|tác phẩm|bài|đoạn trích)\b'
    if re.search(count_pattern, q_lower):
        is_metadata_count = True

    is_work_meta = False
    if result["work_ids"]:
        work_meta_pattern = r'\b(sáng tác năm|năm sáng tác|ra đời năm|viết năm|năm bao nhiêu|hoàn cảnh sáng tác|hoàn cảnh ra đời)\b'
        if re.search(work_meta_pattern, q_lower):
            is_work_meta = True

    CONCEPT_KEYWORDS = [
        "là gì", "định nghĩa", "khái niệm", "đặc điểm",
        "biện pháp tu từ", "chơi chữ", "điệp thanh", "điệp vần",
        "văn bản nghị luận", "luận điểm", "lý lẽ", "bằng chứng",
        "truyện truyền kì", "truyện thơ nôm", "điển tích", "điển cố",
        "văn bản thông tin", "phỏng vấn", "phương tiện phi ngôn ngữ",
        "kết cấu bài thơ", "ngôn ngữ thơ", "thể loại"
    ]
    is_knowledge = any(kw in q_lower for kw in CONCEPT_KEYWORDS)

    # Phân luồng Intent
    if is_metadata_count:
        result["intent"] = "metadata_count"
    elif is_work_meta:
        result["intent"] = "work_meta_info"
    elif is_exact:
        result["intent"] = "exact_display"
    elif is_knowledge:
        result["intent"] = "knowledge_search"
        result["filters"]["the_loai"] = "tri_thuc_ngu_van"
    elif is_hoan_canh:
        result["intent"] = "hoan_canh_info"
    elif is_author:
        result["intent"] = "author_info"
    elif is_metadata:
        result["intent"] = "metadata_list"

    # Gán filter để search hẹp (narrow down) nếu là truy vấn semantic
    if result["intent"] in ("semantic_search", "knowledge_search"):
        if result["work_ids"]:
            result["filters"]["work_ids"] = result["work_ids"]
        elif result["author_id"]:
            result["filters"]["author_id"] = result["author_id"]

    return result


# ════════════════════════════════════════════════════════════
# LAYER 1 — EXACT LOOKUP
# ════════════════════════════════════════════════════════════
def exact_lookup(work_id: str) -> dict:
    work = WORKS_DICT.get(work_id)
    if not work:
        return {}
    author = AUTHORS_DICT.get(work.get("author_id")) if work.get("author_id") else None
    return {
        "source": "exact_lookup",
        "work_id": work.get("id"),
        "ten_bai": work.get("ten_bai"),
        "tac_gia": work.get("tac_gia"),
        "the_loai": work.get("the_loai"),
        "nam_sang_tac": work.get("nam_sang_tac"),
        "hoan_canh": work.get("hoan_canh"),
        "giai_doan": work.get("giai_doan"),
        "lop": work.get("lop"),
        "tap": work.get("tap"),
        "so_bai": work.get("so_bai"),
        "page_ref": work.get("page_ref"),
        "full_text": work.get("full_text"),
        "tieu_su": author[9] if author else None,
        "phong_cach": author[8] if author else None,
    }


def author_lookup(author_id: str) -> dict:
    a_sql = AUTHORS_DICT.get(author_id)
    a_meta = AUTHORS_META.get(author_id, {})
    if not a_sql and not a_meta:
        return {}

    works_map = {}

    # Ưu tiên dữ liệu tác phẩm liên kết trực tiếp trong SQLite
    if a_sql:
        for w in WORKS_DICT.values():
            if w.get("author_id") == author_id:
                works_map[w["id"]] = {
                    "id": w["id"],
                    "ten_bai": w.get("ten_bai"),
                    "the_loai": w.get("the_loai"),
                    "nam_sang_tac": w.get("nam_sang_tac"),
                }

    # Bổ sung từ metadata/authors.json: cac_bai_trong_sgk
    for wid in a_meta.get("cac_bai_trong_sgk", []) or []:
        if wid in WORKS_DICT:
            w = WORKS_DICT[wid]
            works_map[wid] = {
                "id": wid,
                "ten_bai": w.get("ten_bai"),
                "the_loai": w.get("the_loai"),
                "nam_sang_tac": w.get("nam_sang_tac"),
            }
        else:
            works_map.setdefault(wid, {"id": wid, "ten_bai": wid.replace("_", " "), "the_loai": None})

    works = list(works_map.values())

    return {
        "source": "author_lookup",
        "ten_tac_gia": a_sql[1] if a_sql else a_meta.get("ten_tac_gia"),
        "ten_that": a_sql[2] if a_sql else a_meta.get("ten_that"),
        "nam_sinh": a_sql[3] if a_sql else a_meta.get("nam_sinh"),
        "nam_mat": a_sql[4] if a_sql else a_meta.get("nam_mat"),
        "que_quan": a_sql[5] if a_sql else a_meta.get("que_quan"),
        "giai_doan": a_sql[6] if a_sql else a_meta.get("giai_doan"),
        "phong_cach": (a_sql[8] if a_sql and a_sql[8] else a_meta.get("phong_cach")),
        "tieu_su": (a_sql[9] if a_sql and a_sql[9] else a_meta.get("tieu_su")),
        "cac_bai": works,
        "cac_bai_trong_sgk": a_meta.get("cac_bai_trong_sgk", [w["id"] for w in works]),
    }


# ════════════════════════════════════════════════════════════
# LAYER 2 — SEMANTIC SEARCH
# ════════════════════════════════════════════════════════════
def build_qdrant_filter(filters: dict) -> Filter | None:
    conditions = []
    for k, v in filters.items():
        if isinstance(v, list):
            key_name = "work_id" if k == "work_ids" else k
            conditions.append(FieldCondition(key=key_name, match=MatchAny(any=v)))
        else:
            conditions.append(FieldCondition(key=k, match=MatchValue(value=v)))
    return Filter(must=conditions) if conditions else None


def semantic_search(query: str, filters: dict = None, top_k: int = TOP_K_SEARCH) -> list:
    if filters is None:
        filters = {}

    if not _ensure_models_loaded():
        return []
    if not _ensure_qdrant_loaded():
        return []

    query_vec = embed_model.encode(query, normalize_embeddings=True).tolist()
    qfilter = build_qdrant_filter(filters)

    res = qdrant.query_points(
        collection_name=COLLECTION,
        query=query_vec,
        query_filter=qfilter,
        limit=top_k,
        with_payload=True,
        score_threshold=0.3,
    )

    return [
        {
            "chunk_id": h.payload.get("chunk_id"),
            "parent_id": h.payload.get("parent_id"),
            "content": h.payload.get("content", ""),
            "ten_bai": h.payload.get("ten_bai"),
            "tac_gia": h.payload.get("tac_gia"),
            "score": h.score,
        }
        for h in res.points
    ]


def sqlite_fts_search(query: str, filters: dict = None, top_k: int = TOP_K_SEARCH) -> list:
    if filters is None:
        filters = {}
        
    safe_terms = [t for t in re.findall(r'\w+', query) if len(t) > 1]
    if not safe_terms:
        return []
        
    fts_query = " OR ".join(safe_terms)
    
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    sql = "SELECT chunk_id, content, payload_json FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY rank LIMIT ?"
    try:
        cursor.execute(sql, (fts_query, top_k))
        rows = cursor.fetchall()
    except Exception as e:
        print(f"[Sparse] FTS Search Error: {e}")
        rows = []
    finally:
        conn.close()
        
    results = []
    for row in rows:
        chunk_id, content, payload_raw = row
        payload = json.loads(payload_raw) if payload_raw else {}
        
        if "work_ids" in filters and payload.get("work_id") not in filters["work_ids"]:
            continue
        if "author_id" in filters and payload.get("author_id") != filters["author_id"]:
            continue
        if "the_loai" in filters and payload.get("the_loai") != filters["the_loai"]:
            continue
            
        results.append({
            "chunk_id": chunk_id,
            "parent_id": payload.get("parent_id"),
            "content": content,
            "ten_bai": payload.get("ten_bai"),
            "tac_gia": payload.get("tac_gia"),
            "score": 0.5,
        })
    return results


def hybrid_search(query: str, filters: dict = None, top_k: int = TOP_K_SEARCH) -> list:
    dense_results = semantic_search(query, filters=filters, top_k=top_k)
    sparse_results = sqlite_fts_search(query, filters=filters, top_k=top_k)
    
    seen = set()
    combined = []
    for r in dense_results + sparse_results:
        cid = r["chunk_id"]
        if cid not in seen:
            seen.add(cid)
            combined.append(r)
            
    return combined


# ════════════════════════════════════════════════════════════
# LAYER 3 & 4
# ════════════════════════════════════════════════════════════


def rerank(query: str, candidates: list, top_n: int = TOP_K_FINAL) -> list:
    if not candidates:
        return []

    if not _ensure_models_loaded():
        return []
        
    # Truncate content slightly if it is too massive to protect MPS from OOM
    pairs = [(query, c["content"][:2000]) for c in candidates]
    
    # Sử dụng batch_size thấp để tránh lỗi OOM trên MPS
    scores = rerank_model.predict(pairs, batch_size=4)
    
    ranked = sorted(zip(scores, candidates), key=lambda x: x[0], reverse=True)
    result_chunks = []
    for score, c in ranked:
        if score < 0.05: continue
        c["rerank_score"] = float(score)
        result_chunks.append(c)
        if len(result_chunks) >= top_n: break
    return result_chunks


def fetch_parents(child_chunks: list) -> list:
    seen, results = set(), []
    for c in child_chunks:
        pid = c.get("parent_id")
        if pid and pid not in seen:
            seen.add(pid)
            full_text = PARENT_STORE.get(pid, "")
            work_id = pid.replace("_L1", "")
            meta = WORKS_META.get(work_id, {})
            # Loại bỏ template mào đầu từ file text
            matched_chunk = c.get("content", "")
            matched_chunk = re.sub(r'(?i)^Dưới đây là.*?:\n+', '', matched_chunk)
            
            results.append({
                "source": "parent_fetch",
                "work_id": work_id,
                "parent_id": pid,
                "ten_bai": meta.get("ten_bai", c.get("ten_bai")),
                "tac_gia": meta.get("tac_gia", c.get("tac_gia")),
                "the_loai": meta.get("the_loai"),
                "full_text": full_text,
                "matched_chunk": matched_chunk,
                "rerank_score": c.get("rerank_score"),
            })
    return results


# ════════════════════════════════════════════════════════════
# MAIN RETRIEVE
# ════════════════════════════════════════════════════════════
def retrieve(query: str, semantic_query: str = None, verbose: bool = False) -> dict:
    if semantic_query is None:
        semantic_query = query
        
    intent_info = detect_intent(query)
    intent = intent_info["intent"]

    if verbose:
        print(f"🔍 Query : {query} | Semantic: {semantic_query}")
        work_str = ",".join(intent_info['work_ids']) if intent_info['work_ids'] else None
        print(f"📌 Intent : {intent} | work_ids={work_str} | author_id={intent_info['author_id']}")

    if intent == "metadata_count":
        works_lop9 = [w for w in WORKS_DICT.values() if w.get("lop") == 9]
        return {
            "intent": intent,
            "results": [
                {
                    "source": "metadata_count",
                    "scope": "lop_9",
                    "total_works": len(works_lop9),
                    "total_van_ban": len(works_lop9),
                }
            ],
            "pipeline": "SQLite metadata count (~2ms)",
        }

    if intent == "work_meta_info" and intent_info["work_ids"]:
        results = []
        for wid in intent_info["work_ids"]:
            w = WORKS_DICT.get(wid)
            if w:
                results.append(
                    {
                        "source": "work_meta_info",
                        "work_id": w.get("id"),
                        "ten_bai": w.get("ten_bai"),
                        "tac_gia": w.get("tac_gia"),
                        "nam_sang_tac": w.get("nam_sang_tac"),
                        "hoan_canh": w.get("hoan_canh"),
                        "giai_doan": w.get("giai_doan"),
                        "lop": w.get("lop"),
                        "tap": w.get("tap"),
                        "so_bai": w.get("so_bai"),
                        "page_ref": w.get("page_ref"),
                    }
                )
        return {
            "intent": intent,
            "results": results,
            "pipeline": "SQLite work metadata lookup (~2ms)",
        }

    if intent == "metadata_list":
        results = []
        for w in WORKS_DICT.values():
            results.append(
                {
                    "ten_bai": w.get("ten_bai"),
                    "tac_gia": w.get("tac_gia"),
                    "the_loai": w.get("the_loai"),
                    "nam_sang_tac": w.get("nam_sang_tac"),
                    "lop": w.get("lop"),
                }
            )
        return {"intent": intent, "results": results, "pipeline": "SQLite full metadata scan"}
        
    if intent == "hoan_canh_info" and intent_info["work_ids"]:
        results = []
        for wid in intent_info["work_ids"]:
            w = WORKS_DICT.get(wid)
            if w:
                results.append(
                    {
                        "work_id": wid,
                        "ten_bai": w.get("ten_bai"),
                        "tac_gia": w.get("tac_gia"),
                        "nam_sang_tac": w.get("nam_sang_tac"),
                        "hoan_canh": w.get("hoan_canh"),
                    }
                )
        return {"intent": intent, "results": results, "pipeline": "SQLite hoan_canh directly"}

    if intent == "exact_display" and intent_info["work_ids"]:
        results = [exact_lookup(wid) for wid in intent_info["work_ids"]]
        return {
            "intent": intent,
            "results": [r for r in results if r],
            "pipeline": "SQLite exact lookup (~2ms)"
        }

    if intent == "author_info" and intent_info["author_id"]:
        result = author_lookup(intent_info["author_id"])
        return {
            "intent": intent,
            "results": [result] if result else [],
            "pipeline": "SQLite author lookup (~2ms)"
        }

    # Semantic pipeline (lớp 9)
    if verbose:
        print(f"🎯 Filters applied: {intent_info['filters']}")
        
    candidates = hybrid_search(semantic_query, filters=intent_info["filters"])
    top_chunks = rerank(semantic_query, candidates)
    parents = fetch_parents(top_chunks)

    return {
        "intent": intent,
        "results": parents,
        "pipeline": "Hybrid Search (Dense + FTS) → Reranker → Parent fetch"
    }