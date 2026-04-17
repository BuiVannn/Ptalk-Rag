# === Model Selection ===
QUERY_MODEL = "gpt-4o-mini"           # Query understanding (Layer 0+1)
ANSWER_MODEL = "gpt-4o-mini"          # Answer generation (Layer 3)
TEMPERATURE_QUERY = 0.0               # Deterministic cho JSON parsing
TEMPERATURE_ANSWER = 0.85              # Tự nhiên cho trả lời

# === RAG Settings (kế thừa từ retriever.py) ===
COLLECTION_NAME = "sgk_ngu_van_l2"
TOP_K_SEARCH = 20                     # Giảm từ 40 → 20 (tối ưu tốc độ)
TOP_K_FINAL = 5
SCORE_THRESHOLD = 0.6

# === Speed Optimization ===
ENABLE_QUERY_CACHE = True
QUERY_CACHE_SIZE = 500
MAX_CONTEXT_CHARS = 15000             # GPT-4o-mini handles 128k tokens smoothly
STREAMING = True

# === Web Search ===
WEB_SEARCH_PROVIDER = "tavily"        # tavily | google_custom
TAVILY_SEARCH_DEPTH = "basic"         # basic (nhanh) | advanced (chất lượng)
WEB_SEARCH_MAX_RESULTS = 6
WEB_SEARCH_MAX_RESULTS_COMPLEX = 8
WEB_SEARCH_MIN_SCORE = 0.65
WEB_SEARCH_TIMEOUT_SEC = 8
WEB_SEARCH_RETRY_COUNT = 2
WEB_SEARCH_RETRY_BACKOFF_SEC = 0.6
WEB_SEARCH_CONTENT_MAX_CHARS = 1100
WEB_SEARCH_LOG_FILE = ""

WEB_SEARCH_EDU_PREFIX = "SGK lớp 9 Chân trời sáng tạo"

# Tier 1: rollout trước, độ tin cậy cao.
WEB_SEARCH_EDU_DOMAINS_TIER1 = [
    "vietjack.com",
    "loigiaihay.com",
    "vndoc.com",
    "hocmai.vn",
    "olm.vn",
]

# Tier 2: mở rộng khi Tier 1 không đủ kết quả.
WEB_SEARCH_EDU_DOMAINS_TIER2 = [
    "download.vn",
    "hoc24.vn",
    "vuihoc.vn",
    "hoatieu.vn",
    "hanhtrangso.nxbgd.vn",
    "hoctot.nam.name.vn",
    "tailieu.vn",
]
WEB_SEARCH_EDU_USE_TIER2_ON_FAIL = True

WEB_SEARCH_EDU_DOMAINS = WEB_SEARCH_EDU_DOMAINS_TIER1

# Domain cho truy vấn ngoài SGK/thời sự. Có thể tắt filter để mở rộng recall.
WEB_SEARCH_GENERAL_DOMAINS = [
    "vnexpress.net",
    "tuoitre.vn",
    "thanhnien.vn",
    "vietnamnet.vn",
    "laodong.vn",
    "wikipedia.org",
]
WEB_SEARCH_GENERAL_USE_DOMAIN_FILTER = False

# Backward compatibility for existing imports.
WEB_SEARCH_DOMAINS = WEB_SEARCH_EDU_DOMAINS
