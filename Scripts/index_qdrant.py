import json
import numpy as np
import os
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    PayloadSchemaType,
    Filter,
    FieldCondition,
    MatchValue,
    # KHÔNG import Query nữa (đã gây lỗi)
)

# ================= CẤU HÌNH =================
CHUNKS_FILE    = "chunks/level2_child.json"
EMBEDDINGS_DIR = "embeddings"
COLLECTION     = "sgk_ngu_van_l2"
QDRANT_PATH    = "./qdrant_data"

BATCH_SIZE     = 100

# 1. Load data
print("📥 Loading embeddings & chunks...")
embeddings = np.load(f"{EMBEDDINGS_DIR}/level2_embeddings.npy")
ids        = json.load(open(f"{EMBEDDINGS_DIR}/level2_ids.json", encoding="utf-8"))
children   = {c["chunk_id"]: c for c in json.load(open(CHUNKS_FILE, encoding="utf-8"))}

print(f"   Loaded {len(embeddings)} embeddings | Dimension: {embeddings.shape[1]}")

# 2. Kết nối Qdrant
print("🔗 Connecting to Qdrant...")
client = QdrantClient(path=QDRANT_PATH, timeout=60)

if client.collection_exists(COLLECTION):
    print(f"⚠️ Collection '{COLLECTION}' tồn tại → Đang xóa và rebuild...")
    client.delete_collection(COLLECTION)

client.create_collection(
    collection_name=COLLECTION,
    vectors_config=VectorParams(
        size=embeddings.shape[1],
        distance=Distance.COSINE
    )
)

# 3. Payload indexes (chỉ warning ở local mode)
print("🏷️ Creating payload indexes...")
for field in ["ten_bai", "the_loai", "giai_doan", "author_id", "chunk_type", "lop"]:
    try:
        client.create_payload_index(
            collection_name=COLLECTION,
            field_name=field,
            field_schema=PayloadSchemaType.KEYWORD
        )
    except:
        pass

# 4. Upsert vectors
print("📤 Upserting vectors...")
points = []
for i, chunk_id in enumerate(ids):
    chunk = children[chunk_id]
    meta = chunk.get("metadata", {})
    work_id = chunk_id.split("_L")[0]

    payload = {
        "chunk_id":        chunk_id,
        "parent_id":       chunk.get("parent_id"),
        "work_id":         work_id,
        "ten_bai":         meta.get("ten_bai"),
        "tac_gia":         meta.get("tac_gia"),
        "the_loai":        meta.get("the_loai"),
        "giai_doan":       meta.get("giai_doan"),
        "author_id":       meta.get("author_id"),
        "chu_de":          meta.get("chu_de", []),
        "chunk_type":      meta.get("chunk_type"),
        "stanza_index":    meta.get("stanza_index"),
        "paragraph_index": meta.get("paragraph_index"),
        "line_start":      meta.get("line_start"),
        "line_end":        meta.get("line_end"),
        "content":         chunk.get("content", ""),   # Lưu toàn bộ đoạn text cho reranker
        "lop":             9,                          # Khớp với filter lop=9 trong retriever
    }

    points.append(PointStruct(
        id=i,
        vector=embeddings[i].tolist(),
        payload=payload
    ))

    if len(points) >= BATCH_SIZE:
        client.upsert(collection_name=COLLECTION, points=points, wait=True)
        points = []

if points:
    client.upsert(collection_name=COLLECTION, points=points, wait=True)

print(f"\n✅ HOÀN THÀNH: {len(ids)} vectors đã được index vào '{COLLECTION}'")

# ================= TEST QUERY =================
if __name__ == "__main__":
    from sentence_transformers import SentenceTransformer

    MODEL_NAME = "BAAI/bge-m3"        # Phải khớp với model lúc tạo embedding

    print(f"🔄 Loading test model: {MODEL_NAME}")
    test_model = SentenceTransformer(MODEL_NAME, trust_remote_code=True)

    query = "Khổ thơ nào trong Bếp lửa nhắc đến mùi khói?"
    query_vec = test_model.encode(query, normalize_embeddings=True).tolist()

    print("🔍 Searching...")
    res = client.query_points(
        collection_name=COLLECTION,
        query=query_vec,                    # ← FIX Ở ĐÂY: truyền trực tiếp vector
        query_filter=Filter(
            must=[
                FieldCondition(
                    key="ten_bai",
                    match=MatchValue(value="Bếp lửa")
                )
            ]
        ),
        limit=5,
        with_payload=True,
        score_threshold=0.3
    )

    print(f"\n🔍 Test query: '{query}'")
    for hit in res.points:
        p = hit.payload
        loc = f"Khổ {p.get('stanza_index')}" if p.get('stanza_index') is not None \
              else f"Đoạn {p.get('paragraph_index')}"
        
        print(f"   📌 Score: {hit.score:.4f} | {p.get('ten_bai')} | {loc}")
        content_preview = (p.get('content') or "")[:150].replace('\n', ' ')
        print(f"      → {content_preview}...\n")