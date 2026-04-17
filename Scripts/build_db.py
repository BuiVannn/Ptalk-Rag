import sqlite3, json, os

DB_PATH      = "sgk.db"
METADATA_DIR = "metadata"
CHUNKS_DIR   = "chunks"

conn = sqlite3.connect(DB_PATH)
cur  = conn.cursor()

# ================= SCHEMA =================
cur.executescript("""
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS authors (
    author_id TEXT PRIMARY KEY,
    ten_tac_gia TEXT NOT NULL,
    ten_that TEXT,
    nam_sinh INTEGER, nam_mat INTEGER,
    que_quan TEXT, giai_doan TEXT,
    the_loai_chinh TEXT, phong_cach TEXT, tieu_su TEXT,
    cac_bai_trong_sgk TEXT
);

CREATE TABLE IF NOT EXISTS works (
    id TEXT PRIMARY KEY,
    ten_bai TEXT NOT NULL, tac_gia TEXT, author_id TEXT,
    the_loai TEXT, nam_sang_tac INTEGER, hoan_canh TEXT,
    chu_de TEXT, giai_doan TEXT,
    lop INTEGER, tap INTEGER, so_bai INTEGER, page_ref INTEGER,
    full_text TEXT, raw_file TEXT,
    FOREIGN KEY(author_id) REFERENCES authors(author_id)
);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id TEXT PRIMARY KEY,
    parent_id TEXT,
    work_id TEXT,
    chunk_level INTEGER,
    chunk_index INTEGER,
    content TEXT NOT NULL,
    payload_json TEXT,  -- Chứa metadata đầy đủ để sync Qdrant sau
    FOREIGN KEY(work_id) REFERENCES works(id)
);

CREATE VIRTUAL TABLE IF NOT EXISTS works_fts USING fts5(
    id, ten_bai, tac_gia, hoan_canh, full_text,
    content='works', content_rowid='rowid'
);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    chunk_id, content, payload_json,
    content='chunks', content_rowid='rowid'
);
""")

# ================= INSERT DATA =================
# 1. Authors
authors = json.load(open(f"{METADATA_DIR}/authors.json", encoding="utf-8"))
for a in authors:
    cur.execute("""INSERT OR REPLACE INTO authors VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (a["author_id"], a["ten_tac_gia"], a.get("ten_that"),
         a.get("nam_sinh"), a.get("nam_mat"), a.get("que_quan"),
         a.get("giai_doan"), json.dumps(a.get("the_loai_chinh", []), ensure_ascii=False),
         a.get("phong_cach"), a.get("tieu_su"),
         json.dumps(a.get("cac_bai_trong_sgk", []), ensure_ascii=False)))
print(f"✅ Authors: {len(authors)}")

# 2. Works
works_idx = json.load(open(f"{METADATA_DIR}/works_index.json", encoding="utf-8"))
parents   = {p["chunk_id"].replace("_L1", ""): p 
             for p in json.load(open(f"{CHUNKS_DIR}/level1_parent.json", encoding="utf-8"))}

for w in works_idx:
    ft = parents.get(w["id"], {}).get("content", "")
    cur.execute("""INSERT OR REPLACE INTO works VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (w["id"], w["ten_bai"], w["tac_gia"], w.get("author_id"),
         w.get("the_loai"), w.get("nam_sang_tac"), w.get("hoan_canh"),
         json.dumps(w.get("chu_de", []), ensure_ascii=False),
         w.get("giai_doan"), w.get("lop"), w.get("tap"),
         w.get("so_bai"), w.get("page_ref"), ft, w.get("raw_file")))
print(f"✅ Works: {len(works_idx)}")

# 3. Chunks (Level 1 + Level 2)
all_chunks = (
    json.load(open(f"{CHUNKS_DIR}/level1_parent.json", encoding="utf-8")) +
    json.load(open(f"{CHUNKS_DIR}/level2_child.json",  encoding="utf-8"))
)
for c in all_chunks:
    work_id = c["chunk_id"].split("_L")[0]
    payload = json.dumps(c["metadata"], ensure_ascii=False)
    cur.execute("""INSERT OR REPLACE INTO chunks 
                   VALUES (?,?,?,?,?,?,?)""",
        (c["chunk_id"], c.get("parent_id"), work_id,
         c["chunk_level"], c.get("chunk_index", 0), 
         c["content"], payload))

# Rebuild FTS
cur.execute("INSERT INTO works_fts(works_fts) VALUES('rebuild')")
cur.execute("INSERT INTO chunks_fts(chunks_fts) VALUES('rebuild')")

conn.commit()
conn.close()
print(f"✅ Chunks: {len(all_chunks)} | DB sẵn sàng: {DB_PATH}")