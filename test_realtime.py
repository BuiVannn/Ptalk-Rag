"""
Test latency + accuracy cho Realtime LLM Handler
Simulate các câu hỏi STT thực tế (có lỗi chính tả, thiếu dấu)
"""
import asyncio
import time
import sys
import os
from pathlib import Path
from dotenv import load_dotenv

# Ensure the project root is in the path so we can import everything properly
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

load_dotenv(Path(__file__).resolve().parent / ".env")

from llm_handler import RealtimeLLMHandler

# Câu hỏi giả lập STT (có lỗi)
# TEST_QUERIES = [
#     # STT lỗi nhẹ
#     "doc cho toi bai tho bep lua",
#     "tac gia nguyen du que o dau",
#     "giai thich khai niem bien phap tu tu",

#     # STT đúng
#     "đọc khổ đầu bài Truyện Kiều",
#     "phân tích nhân vật Vũ Nương",
#     "liệt kê các bài thơ trong SGK lớp 9",

#     # Cần web search
#     "giải bài tập vật lý chương 1 lớp 9",
#     "đề thi thử vào 10 môn văn",
#     "thế năng là gì? công thức tính thế năng hấp dẫn"
# ]
# TEST_QUERIES = [
#     # Dạng 1: Trích dẫn chính xác (Test khả năng tìm child chunk)
#     "Trong bài thơ Quê hương của Tế Hanh, câu thơ nào miêu tả cánh buồm được ví như 'mảnh hồn làng'? Hãy trích nguyên văn.",
    
#     "Tìm trong bài Bếp lửa của Bằng Việt, khổ thơ nào có câu 'Cháu thương bà biết mấy nắng mưa'?",
    
#     "Trong văn bản 'Chuyện người con gái Nam Xương', khi bị chồng nghi oan, Vũ Nương đã than khóc và gieo mình xuống sông nào? Trích dẫn câu nói cuối cùng của nàng trước khi tự vẫn.",
    
#     "Đoạn trích 'Thuý Kiều báo ân, báo oán' kể về việc Thúy Kiều tha bổng cho ai? Hãy trích lời lẽ của nhân vật đó khiến Kiều quyết định tha thứ.",

#     # Dạng 2: Tổng hợp, giải thích (Test khả năng hiểu ngữ cảnh + parent chunk)
#     "Phân tích hình ảnh 'đầu súng trăng treo' xuất hiện trong bài thơ nào của chương trình Ngữ văn 9? (Lưu ý: bài này KHÔNG nằm trong 25 file, để test fallback)",
    
#     "Theo tác giả Chu Văn Sơn trong bài 'Về hình tượng bà Tú', vì sao hai câu đề của bài thơ 'Thương vợ' được coi là hay nhất?",
    
#     "Qua văn bản 'Nhân vật lí tưởng trong kết thúc của truyện cổ tích thần kì', hãy cho biết kết thúc của truyện cổ tích thần kì thường có mô-típ nào và phản ánh ước mơ gì của nhân dân?",
    
#     "Văn bản 'Cột cờ Thủ Ngữ' đã trải qua những giai đoạn lịch sử nào và mang ý nghĩa ra sao đối với người dân Sài Gòn?",

#     # Dạng 3: Tìm kiếm siêu dữ liệu (Test khả năng lọc metadata)
#     "Nhà thơ Thanh Hải quê ở đâu? Ông viết bài thơ 'Mùa xuân nho nhỏ' trong hoàn cảnh nào?",
    
#     "Hãy liệt kê tất cả các tác phẩm thuộc thể loại 'truyện truyền kì' có trong sách giáo khoa Ngữ văn 9 tập 1 (bộ Chân trời sáng tạo).",
    
#     "Bài 'Dế chọi' của Bồ Tùng Linh nằm trong tác phẩm nổi tiếng nào? Nhân vật Thành Danh đã tìm được con dế thần ở đâu?",
# ]

TEST_QUERIES = [
    # Metadata regression
    "sách giáo khoa lớp 9 có bao nhiêu văn bản",
    "bài vẻ đẹp sông đà sáng tác năm bao nhiêu",

    # # 1. Test Web Search / Kiến thức ngoài sách (Ngắn, thiếu chủ ngữ)
    "biết bài dế chọi không?",
    
    # # 2. Test chống ảo giác (Bẫy sai khối lớp - STTT là của lớp 6)
    "lớp 9 có bài nào về sơn tinh thuỷ tinh không?",
    
    # # 3. Test truy xuất chính xác (Yêu cầu hành động cộc lốc)
    "đọc 2 câu đầu bài đồng chí nghe thử.",
    
    # # 4. Test Query siêu dữ liệu (Metadata filter nhanh)
    "sách này có bài nào của nguyễn du không?",
    
    # # 5. Test tìm kiếm ngữ nghĩa mờ (Không nhớ tên bài, không nhớ tác giả)
    "có bài nào viết về bộ đội không nhỉ?"
    # "Ê tính delta phẩy của phương trình bậc 2 kiểu gì ấy nhỉ, cho xin công thức với.",
    # "Bên môn Hóa 9 á, cho sắt (Fe) vào axit H2SO4 đặc nóng thì nó ra khí gì vậy?",
    # "Nhắc nhẹ tui định luật Ôm bên Vật lí 9 phát biểu sao đi, quên sạch rồi.",
    # "Lai hai cặp tính trạng của Men-đen ra tỉ lệ kiểu hình như nào á?",

    # # --- Nhóm 2: Các môn Khoa học Xã hội (Sử, Địa, GDCD) ---
    # "Việt Nam gia nhập ASEAN vào năm nào bên môn Địa lý ấy nhỉ?",
    # "Trận Điện Biên Phủ trên không diễn ra vào năm bao nhiêu?",
    # "Thế nào là quyền tự do kinh doanh trong môn Giáo dục công dân 9?",

    # # --- Nhóm 3: Kiến thức chung / Thông tin thời gian thực (Test API Search mạnh nhất) ---
    # "Ê nay giá vàng 9999 bao nhiêu tiền một chỉ rồi, mẹ tớ đang tính đi mua.",
    # "Dự báo thời tiết ngày mai ở Hà Nội thế nào, có mưa không để tớ còn mang ô?",
    # "Đội nào vô địch World Cup 2022 ấy nhỉ?",
    
    # # --- Nhóm 4: Bẫy "Văn học nhưng ngoài sách lớp 9" (Rất dễ nhầm lẫn) ---
    # "Tóm tắt truyện Lão Hạc của Nam Cao giùm mình với.",
    # # (Bẫy: Lão Hạc học ở lớp 8. RAG sẽ không tìm thấy trong DB lớp 9 và bắt buộc phải bật Web Search).
    # "Đọc cho mình nghe bài thơ Tràng giang của Huy Cận đi."
    # (Bẫy: Tràng giang thuộc chương trình cấp 3, không có trong SGK lớp 9).
]

async def main():
    if not os.getenv("OPENAI_API_KEY"):
        print("❌ Lỗi: OPENAI_API_KEY chưa được set trong .env")
        return

    handler = RealtimeLLMHandler(verbose=True)
    latencies = []
    rag_hits = 0
    web_hits = 0
    answered = 0

    for q in TEST_QUERIES:
        print(f"\n{'='*60}")
        print(f"🎤 STT Input: {q}")
        t0 = time.perf_counter()

        result = await handler.process_full(q)

        latency = (time.perf_counter() - t0) * 1000
        latencies.append(latency)
        if (result.get("rag_results") or 0) > 0:
            rag_hits += 1
        if (result.get("web_results") or 0) > 0:
            web_hits += 1
        if result.get("answer"):
            answered += 1
        print(f"✅ Cleaned: {result['query_info'].get('cleaned')}")
        print(f"📝 Enriched: {result['query_info'].get('enriched')}")
        print(f"🎯 Intent: {result['query_info'].get('intent')}")
        print(f"🌐 Web needed: {result['query_info'].get('needs_web')}")
        print(f"🧭 Route: {result.get('route', {}).get('strategy')} | mode={result.get('mode')}")
        print(f"📚 RAG results: {result.get('rag_results')} | 🌍 Web results: {result.get('web_results')}")
        print(f"⚡ Total latency: {latency:.0f}ms")
        print(f"📄 Answer preview:\n{result['answer']}")

    if latencies:
        lat_sorted = sorted(latencies)
        p50 = lat_sorted[len(lat_sorted) // 2]
        p95_idx = min(len(lat_sorted) - 1, int(len(lat_sorted) * 0.95))
        p95 = lat_sorted[p95_idx]
        total = len(latencies)
        print(f"\n{'='*60}")
        print("📊 RUN SUMMARY")
        print(f"Queries: {total}")
        print(f"Answered: {answered}/{total}")
        print(f"RAG hit: {rag_hits}/{total}")
        print(f"Web hit: {web_hits}/{total}")
        print(f"Latency p50: {p50:.0f}ms | p95: {p95:.0f}ms")

if __name__ == "__main__":
    asyncio.run(main())
