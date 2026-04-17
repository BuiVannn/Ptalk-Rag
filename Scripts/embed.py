import json
import numpy as np
import os
from sentence_transformers import SentenceTransformer

# ================= CẤU HÌNH =================
CHUNKS_FILE = "chunks/level2_child.json"
OUTPUT_DIR = "embeddings"
MODEL_NAME = "BAAI/bge-m3"          # Ưu tiên dùng cái này
BATCH_SIZE = 16                     # BGE-M3 khá nặng

os.makedirs(OUTPUT_DIR, exist_ok=True)

# 1. Load model
print(f"🧠 Loading model: {MODEL_NAME}")

try:
    model = SentenceTransformer(
        MODEL_NAME,
        trust_remote_code=True,
        # device="mps" nếu bạn muốn dùng GPU trên Mac (Apple Silicon)
    )
    print(f"✅ Loaded {MODEL_NAME} thành công!")
except Exception as e:
    print(f"❌ Lỗi load {MODEL_NAME}: {e}")
    print("💡 Fallback sang model Việt Nam...")
    MODEL_NAME = "AITeamVN/Vietnamese_Embedding"
    model = SentenceTransformer(MODEL_NAME, trust_remote_code=True)

VECTOR_SIZE = model.get_embedding_dimension()
print(f"✅ Model loaded | Vector dim: {VECTOR_SIZE} | Model: {MODEL_NAME}")

# 2. Load chunks
children = json.load(open(CHUNKS_FILE, encoding="utf-8"))
texts = [c["content"] for c in children]
ids = [c["chunk_id"] for c in children]

# 3. Embedding
print(f"🚀 Embedding {len(texts)} child chunks...")

encode_kwargs = {
    "batch_size": BATCH_SIZE,
    "show_progress_bar": True,
    "normalize_embeddings": True
}

if "bge-m3" in MODEL_NAME.lower():
    encode_kwargs["prompt_name"] = "query"   # hoặc "s2p_query" tùy mục đích

embeddings = model.encode(texts, **encode_kwargs)

# 4. Lưu
np.save(f"{OUTPUT_DIR}/level2_embeddings.npy", embeddings)
json.dump(ids, open(f"{OUTPUT_DIR}/level2_ids.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

print(f"\n✅ HOÀN THÀNH: {len(embeddings)} embeddings | Model: {MODEL_NAME}")