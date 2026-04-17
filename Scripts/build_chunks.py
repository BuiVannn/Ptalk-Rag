import os, json, re, yaml, shutil
from pathlib import Path

# ================= CẤU HÌNH =================
RAW_DIR      = "raw"
METADATA_DIR = "metadata"
OUTPUT_DIR   = "chunks"
OVERLAP_SENTENCES = 1  # Chỉ áp dụng cho văn xuôi/tùy bút

# Tự động dọn sạch output cũ để tránh file rác
if os.path.exists(OUTPUT_DIR):
    shutil.rmtree(OUTPUT_DIR)
os.makedirs(f"{OUTPUT_DIR}/level1_parent", exist_ok=True)
os.makedirs(f"{OUTPUT_DIR}/level2_child",  exist_ok=True)

# Load metadata
works_index = {w["id"]: w for w in json.load(
    open(f"{METADATA_DIR}/works_index.json", encoding="utf-8")
)}
taxonomy    = json.load(
    open(f"{METADATA_DIR}/taxonomy.json", encoding="utf-8")
)

# ================= UTILS =================
def normalize_text(text: str) -> str:
    """Chuẩn hóa line breaks, loại bỏ khoảng trắng thừa, giữ nguyên cấu trúc khổ/đoạn."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r'[ \t]+', ' ', text)
    text = re.sub(r'\n\s*\n', '\n\n', text).strip()
    return text

def chunk_poetry(text: str, slug: str) -> list:
    """Tách thơ theo khổ, giữ nguyên dòng, gán anchor chính xác."""
    raw_stanzas = re.split(r'\n\s*\n', text)
    stanzas = [s.strip().split('\n') for s in raw_stanzas if s.strip()]
    
    chunks = []
    global_line = 0
    for idx, stanza_lines in enumerate(stanzas, 1):
        content = '\n'.join(stanza_lines)
        start_line = global_line + 1
        global_line += len(stanza_lines)
        chunks.append({
            "chunk_id":    f"{slug}_L2_{idx}",
            "content":     content,
            "metadata": {
                "stanza_index": idx,
                "line_start": start_line,
                "line_end": global_line,
                "chunk_type": "stanza"
            }
        })
    return chunks

def chunk_prose(text: str, slug: str, overlap: int = OVERLAP_SENTENCES) -> list:
    """Tách văn xuôi/tùy bút/nghị luận theo đoạn, thêm overlap câu cuối đoạn trước an toàn bằng underthesea."""
    try:
        from underthesea import sent_tokenize
    except ImportError:
        def sent_tokenize(t): return re.split(r'(?<=[.!?])\s+', t)

    paragraphs = [p.strip() for p in re.split(r'\n\s*\n', text) if p.strip()]
    chunks = []
    for i, para in enumerate(paragraphs, 1):
        content = para
        if i > 1 and overlap > 0:
            prev = paragraphs[i-2]
            sentences = sent_tokenize(prev)
            if len(sentences) > overlap:
                tail = ' '.join(sentences[-overlap:])
                content = f"{tail} {content}"
        chunks.append({
            "chunk_id":    f"{slug}_L2_{i}",
            "content":     content,
            "metadata": {
                "paragraph_index": i,
                "chunk_type": "paragraph"
            }
        })
    return chunks

def chunk_knowledge(text: str, slug: str) -> list:
    """Tách văn bản Kiến thức Ngữ văn kết hợp Markdown Heading vào paragraph."""
    lines = text.split('\n')
    chunks = []
    current_heading = ""
    current_para = []
    chunk_idx = 1
    
    def flush_para():
        nonlocal chunk_idx, current_para
        para_text = '\n'.join(current_para).strip()
        if para_text:
            content = f"[{current_heading}] {para_text}" if current_heading else para_text
            chunks.append({
                "chunk_id": f"{slug}_L2_{chunk_idx}",
                "content": content,
                "metadata": {
                    "paragraph_index": chunk_idx,
                    "chunk_type": "knowledge_section",
                    "heading": current_heading
                }
            })
            chunk_idx += 1
        current_para = []

    for line in lines:
        if line.startswith('#'):
            flush_para()
            current_heading = line.lstrip('#').strip()
        elif line.strip() == '':
            flush_para()
        else:
            current_para.append(line)
            
    flush_para()
    return chunks

# ================= MAIN PIPELINE =================
all_parents, all_children = [], []
errors = []

for fname in sorted(os.listdir(RAW_DIR)):
    if not fname.endswith(".txt"): continue
    slug = fname.replace(".txt", "")
    filepath = os.path.join(RAW_DIR, fname)

    try:
        # 1. Parse YAML frontmatter với Robust Fallback
        with open(filepath, encoding="utf-8") as f:
            raw = f.read()
        parts = raw.split("---", 2)
        if len(parts) < 3:
            errors.append(f"⚠️ {fname}: Thiếu block YAML")
            continue

        # Try chuẩn YAML → nếu lỗi dùng parser thủ công
        try:
            local_meta = yaml.safe_load(parts[1]) or {}
        except yaml.YAMLError:
            print(f"   ⚠️ YAML lỗi ({fname}), kích hoạt fallback parser...")
            local_meta = {}
            for line in parts[1].split('\n'):
                line = line.strip()
                if ':' in line:
                    k, v = line.split(':', 1)
                    local_meta[k.strip()] = v.strip().strip('"').strip("'").strip()

        # Fix: Vượt quyền ghi đè Slug ID từ metadata thay vì dùng tên file (Cần thiết do name raw file khác id)
        slug = local_meta.get("id", slug)

        full_text = normalize_text(parts[2])
        if not full_text:
            errors.append(f"⚠️ {fname}: Nội dung rỗng sau YAML")
            continue

        # 2. Merge metadata (works_index ưu tiên, bù đắp nếu YAML thiếu)
        global_meta = works_index.get(slug, {})
        meta = {**local_meta, **global_meta}
        meta.pop("raw_file", None)
        
        # 3. Genre-aware chunking
        genre = str(meta.get("the_loai") or meta.get("loai", "")).lower()
        is_poetry = any(k in genre for k in ["thơ", "truyện thơ"])
        is_knowledge = any(k in genre for k in ["tri_thuc", "tri thức", "kiến thức"])
        
        if is_poetry:
            children = chunk_poetry(full_text, slug)
        elif is_knowledge:
            children = chunk_knowledge(full_text, slug)
        else:
            children = chunk_prose(full_text, slug)

        # 4. Build Parent (Level 1)
        parent = {
            "chunk_id":    f"{slug}_L1",
            "parent_id":   None,
            "chunk_level": 1,
            "content":     full_text,
            "metadata": {
                "ten_bai": meta.get("ten_bai") or meta.get("ten"),
                "tac_gia": meta.get("tac_gia"),
                "the_loai": meta.get("the_loai") or meta.get("loai"),
                "chu_de": meta.get("chu_de", []),
                "giai_doan": meta.get("giai_doan"),
                "author_id": meta.get("author_id"),
                "line_count": len(full_text.split('\n')),
                "chunk_type": "full_work"
            }
        }
        all_parents.append(parent)

        # 5. Build Children (Level 2) + Enrich Metadata & Context Prefix Injection
        base_meta = {
            "ten_bai": meta.get("ten_bai") or meta.get("ten") or "Chưa phân loại",
            "tac_gia": meta.get("tac_gia") or "",
            "the_loai": meta.get("the_loai") or meta.get("loai") or "",
            "chu_de": meta.get("chu_de", []),
            "giai_doan": meta.get("giai_doan") or "",
            "author_id": meta.get("author_id") or ""
        }
        for child in children:
            child["parent_id"]   = f"{slug}_L1"
            child["chunk_level"] = 2
            
            child_meta = {**base_meta, **child["metadata"]}
            child["metadata"] = child_meta
            
            # --- CONTEXT PREFIX INJECTION ---
            prefix = f"[Tác phẩm: {child_meta['ten_bai']}"
            if child_meta.get('tac_gia'): 
                prefix += f" | Tác giả: {child_meta['tac_gia']}"
            if child_meta.get('the_loai'): 
                prefix += f" | Thể loại: {child_meta['the_loai']}"
                
            # Vị trí khổ / mục
            if "stanza_index" in child_meta:
                prefix += f" | Khổ: {child_meta['stanza_index']}"
            elif "paragraph_index" in child_meta:
                prefix += f" | Đoạn: {child_meta['paragraph_index']}"
                
            if child_meta.get('heading'):
                prefix += f" | Mục: {child_meta['heading']}"
                
            # Chủ đề
            if child_meta.get('chu_de'):
                chu_de_str = ", ".join(child_meta['chu_de'])
                prefix += f" | Chủ đề: {chu_de_str}"
            prefix += "]"

            # Gắn chết prefix vào content chính
            original_content = child["content"]
            child["content"] = f"{prefix}\n{original_content}"

            all_children.append(child)

        print(f"✅ {slug} | Thể loại: {genre} | {len(children)} child chunks")

    except Exception as e:
        errors.append(f"❌ {fname}: {str(e)}")

# ================= GHI OUTPUT =================
def save_json(data, path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

save_json(all_parents,  f"{OUTPUT_DIR}/level1_parent.json")
save_json(all_children, f"{OUTPUT_DIR}/level2_child.json")

print(f"\n📦 HOÀN THÀNH: {len(all_parents)} parents | {len(all_children)} children")
if errors:
    print("\n⚠️ Lỗi xử lý:")
    for e in errors: print(f"   {e}")