# Ptalk-Rag

Hệ thống RAG + LLM đóng vai trò trợ giảng học tập lớp 9 (trọng tâm là môn Ngữ văn). Hệ thống cung cấp các tính năng nổi bật:
- **Truy vấn SGK** từ dữ liệu nội bộ (Sử dụng kiến trúc RAG).
- **Mở rộng tìm kiếm Web** (Web Search) khi câu hỏi vượt quá phạm vi sách giáo khoa.
- **Trả lời Streaming (thời gian thực)** phù hợp cho tích hợp Voice/Chat realtime.
- **Metadata QA** đảm bảo tính chính xác cho các thông tin thực tế (fact) như năm sáng tác, thông tin tác giả/tác phẩm.

Tài liệu này sẽ hướng dẫn bạn từng bước từ cài đặt môi trường, xây dựng dữ liệu (build pipeline) cho đến chạy thử nghiệm và gỡ lỗi hệ thống.

---

## 1. Yêu cầu hệ thống

Trước khi bắt đầu, hãy đảm bảo máy tính của bạn đã cài đặt các phần mềm sau:
- **Python:** Phiên bản `3.10` trở lên.
- **Hệ điều hành:** macOS, Linux hoặc Windows (Dự án hiện đang hoạt động ổn định nhất trên macOS/Linux).
- **API Keys:**
  - `OPENAI_API_KEY`: Bắt buộc để chạy mô hình ngôn ngữ (LLM).
  - `TAVILY_API_KEY`: Tùy chọn, cần thiết nếu muốn bật tính năng tìm kiếm Web.

---

## 2. Hướng dẫn cài đặt từng bước

### Bước 2.1: Clone mã nguồn
Mở Terminal/Command Prompt và tải hoặc di chuyển đến thư mục mã nguồn của bạn:
```bash
cd /path/to/Ptalk_Rag
```

### Bước 2.2: Tạo môi trường ảo (Virtual Environment)
Sử dụng môi trường ảo giúp cô lập các thư viện của dự án, tránh xung đột với hệ thống.

**Cách 1: Sử dụng venv (Khuyên dùng)**
```bash
python3 -m venv .venv
# Kích hoạt trên macOS/Linux:
source .venv/bin/activate
# Kích hoạt trên Windows:
.venv\Scripts\activate
```

**Cách 2: Sử dụng Conda**
```bash
conda create -n ptalk_rag python=3.10 -y
conda activate ptalk_rag
```

### Bước 2.3: Cài đặt các thư viện phụ thuộc
Cài đặt các gói tối thiểu cho quá trình xử lý LLM:
```bash
pip install -r requirements_llm.txt
```

**Nếu bạn muốn xây dựng lại (rebuild) toàn bộ hệ thống RAG**, bạn sẽ cần cài đặt thêm các thư viện xử lý vector và data như sau:
```bash
pip install sentence-transformers qdrant-client numpy pyyaml underthesea
```

### Bước 2.4: Cấu hình biến môi trường (API Keys)
Tạo file cấu hình `.env` dựa trên file mẫu:
```bash
cp .env.example .env
```
Mở file `.env` bằng trình chỉnh sửa văn bản và điền các API Key của bạn:
```env
OPENAI_API_KEY=sk-your-openai-api-key-here
TAVILY_API_KEY=tvly-your-tavily-api-key-here   # Tuỳ chọn, dùng cho Web Search
```
*Lưu ý: Nếu không có `OPENAI_API_KEY`, hệ thống sẽ không thể khởi chạy. Nếu không có `TAVILY_API_KEY`, hệ thống sẽ tự động bỏ qua tính năng tìm kiếm Web.*

---

## 3. Xây dựng dữ liệu RAG (Rebuild Pipeline)

Hệ thống cần dữ liệu từ các file văn bản thô (thư mục `Raw/`) để chia nhỏ (chunk), nhúng (embed) và lưu vào cơ sở dữ liệu (Qdrant & SQLite).

**Lưu ý quan trọng trước khi Rebuild:** 
- Script tạo chunk (như `Scripts/build_chunks.py`) mặc định đọc thư mục `raw/` (chữ thường). 
- Hãy chắc chắn bạn đã đồng bộ tên thư mục nếu máy bạn chỉ có `Raw/` (chữ hoa) bằng lệnh sau:
```bash
cp -R Raw raw
```

**Cách 1: Chạy tự động bằng một lệnh duy nhất**
```bash
bash rebuild_rag.sh
```

**Cách 2: Chạy thủ công từng bước**
```bash
# 1. Tạo chunk level 1 và 2 từ tài liệu thô
python Scripts/build_chunks.py

# 2. Khởi tạo và lưu vào SQLite Database kèm FTS
python Scripts/build_db.py

# 3. Vector hoá các văn bản (Tạo Embeddings)
python Scripts/embed.py

# 4. Bơm Vector vào Qdrant Local Database
python Scripts/index_qdrant.py
```

### Thêm dữ liệu mới vào hệ thống:
1. Thêm/cập nhật file văn bản gốc (`.md`, `.txt`) vào thư mục `raw/`. Đảm bảo file có YAML frontmatter hợp lệ (`id`, `ten_bai`, `tac_gia`, ...).
2. Cập nhật thông tin trong `metadata/authors.json` và `metadata/works_index.json`.
3. Chạy lại quá trình Rebuild như hướng dẫn ở trên.

*(Mẹo: Nếu bị lỗi format YAML ở các file gốc vì ký tự `:`. Bạn có thể chạy helper `python Scripts/fix_yaml.py`)*

---

## 4. Chạy thử nghiệm hệ thống

Sau khi đã cài đặt xong môi trường và chuẩn bị dữ liệu, bạn có thể kiểm tra hệ thống.

### 4.1. Chạy tương tác qua Terminal (Interactive CLI)
Tương tác trực tiếp bằng câu hỏi:
```bash
python test_llm_cli.py
```

**Các cờ (flags) hữu ích:**
- **Che do streaming (hiển thị câu trả lời dạng gõ chữ):**
  ```bash
  python test_llm_cli.py --stream
  ```
- **Che do verbose (xem chi tiết Router, Mode, Latency):**
  ```bash
  python test_llm_cli.py --verbose
  ```

### 4.2. Chạy kiểm thử hàng loạt (Batch Test & Latency)
Để hệ thống tự động chạy một tập câu hỏi test, đồng thời in ra thống kê hiệu suất (Latency, chiến lược được chọn):
```bash
python test_realtime.py
```

---

## 5. Tích hợp vào mã nguồn Python

Bạn có thể dễ dàng nhúng hệ thống này vào các dự án Python hoặc API backend khác (như FastAPI/Flask).

### Trả về Full Response
```python
import asyncio
from llm_handler import RealtimeLLMHandler

async def main():
    handler = RealtimeLLMHandler(verbose=True)
    result = await handler.process_full("Bài Bếp Lửa được sáng tác năm bao nhiêu?")
    print(result["answer"])

asyncio.run(main())
```

### Trả về Streaming Response
```python
import asyncio
from llm_handler import RealtimeLLMHandler

async def main():
    handler = RealtimeLLMHandler()
    async for token in handler.process_stream("Tóm tắt ý nghĩa bài Bếp Lửa"):
        print(token, end="", flush=True)

asyncio.run(main())
```

---

## 6. Cấu trúc thư mục dự án (Tóm tắt)

```text
Ptalk_Rag/
├── core/                  # Các module logic lõi (router, query_processor, answer_generator)
├── config/                # Chứa cấu hình cài đặt (settings.py) và các LLM prompts (prompts.py)
├── tools/                 # Các công cụ mở rộng (ví dụ: web_search.py)
├── Scripts/               # Kịch bản xây dựng dữ liệu và indexing
├── raw/ (hoặc Raw/)       # Thư mục chứa dữ liệu đầu vào gốc (SGK)
├── chunks/, qdrant_data/  # Nơi lưu trữ data đã xử lý (Vector, Chunk)
├── metadata/              # Lưu trữ JSON thông tin thực tế QA 
├── sgk.db                 # Database SQLite
├── llm_handler.py         # File điều phối toàn bộ luồng xử lý chính
└── rebuild_rag.sh         # Script bash thực thi toàn bộ luồng RAG
```

*(Lưu ý: Bạn có thể tinh chỉnh các chỉ số như model AI, ngưỡng threshold, web search domain thông qua file `config/settings.py`)*

---

## 7. Xử lý sự cố (Troubleshooting)

### 1. Báo lỗi `OPENAI_API_KEY is missing`
- Đảm bảo bạn đã sao chép `.env.example` thành `.env` và điền key hợp lệ. Đảm bảo chạy lệnh terminal từ thư mục chứa file `.env`.

### 2. Tìm kiếm Web không ra kết quả
- Kiểm tra `TAVILY_API_KEY`.
- Đảm bảo có kết nối internet.
- Ngưỡng điểm số yêu cầu có thể đang cao. Hãy kiểm tra biến `WEB_SEARCH_MIN_SCORE` trong phần cài đặt.

### 3. Lỗi khoá (Lock) Qdrant Local
- Có một tiến trình/terminal khác đang giữ kết nối (lock) thư mục `qdrant_data`. Hãy đóng các terminal cũ hoặc process bị treo và chạy lại.

### 4. Lỗi format ngoặc nhọn `{}` khi đổi Prompts
- Hệ thống render thay thế prompt qua format `{context}` và `{query}`. Cần tránh dùng các chuỗi string format truyền thống chứa `{}` khi định nghĩa template dài trong `config/prompts.py`.

### 5. Chất lượng trả lời thực tế (fact) không đúng
- Hệ thống ưu tiên Metadata guardrail. Nếu vẫn sai, kiểm tra lại nội dung đầu vào thực sự của bạn trong `metadata/works_index.json` hoặc trong `Scripts/retriever.py`.
