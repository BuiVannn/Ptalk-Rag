# test_retriever.py
from retriever import retrieve

queries = [
    # ====== DẠNG 1: TRÍCH DẪN CHÍNH XÁC (TEST CHILD CHUNK) ======
    "Khổ thơ nào trong bài Bếp lửa nhắc đến mùi khói? Trích nguyên văn khổ thơ đó.",
    
    "Trong bài Quê hương của Tế Hanh, câu thơ nào miêu tả cánh buồm?",
    
    "Hãy trích 4 câu thơ đầu bài Mùa xuân nho nhỏ của Thanh Hải.",
    
    "Trong đoạn trích Lục Vân Tiên cứu Kiều Nguyệt Nga, câu thơ nào thể hiện rõ nhất tinh thần 'kiến ngãi bất vi'?",
    
    "Tìm câu thơ trong bài Sơn Tinh, Thuỷ Tinh của Nguyễn Nhược Pháp miêu tả Sơn Tinh cưỡi bạch hổ.",
    
    "Trong truyện Dế chọi, Thành Danh đã bắt được con dế ở đâu? Trích dẫn chi tiết.",
    
    "Cụm từ 'tấm lòng son' trong bài Bánh trôi nước có ý nghĩa gì? Hãy trích câu thơ liên quan.",
    
    "Trong bài Thơ ca của Ra-xun Gam-da-tốp, tác giả so sánh thơ với những hình ảnh nào?",

    # ====== DẠNG 2: HIỂU VÀ TỔNG HỢP (TEST LEVEL 1 + LLM) ======
    "Tóm tắt nội dung bài thơ Bếp lửa của Bằng Việt trong 3-4 câu.",
    
    "Phân tích vẻ đẹp của hình tượng người phụ nữ qua bài thơ Bánh trôi nước của Hồ Xuân Hương.",
    
    "Tại sao nói Sông Đà trong tùy bút của Nguyễn Tuân vừa 'hung bạo' vừa 'trữ tình'?",
    
    "Nhân vật Vũ Nương trong Chuyện người con gái Nam Xương có những phẩm chất gì đáng quý?",
    
    "Kết thúc của truyện cổ tích thần kì thường có đặc điểm gì theo bài Nhân vật lí tưởng...?",
    
    "Hãy so sánh hình ảnh người phụ nữ trong bài Bánh trôi nước và nhân vật Vũ Nương?",

    # ====== DẠNG 3: METADATA / FILTER (TEST TÌM KIẾM THEO THỂ LOẠI, TÁC GIẢ) ======
    "Tác giả Nguyễn Du quê ở đâu? Sáng tác tác phẩm nào trong SGK Ngữ văn 9?",
    
    "Những tác phẩm nào trong sách giáo khoa Ngữ văn 9 tập 1 thuộc thể loại truyện truyền kì?",
    
    "Liệt kê các bài thơ trong SGK Ngữ văn 9 tập 1 (bài 1 đến bài 5).",
    
    "Bài 'Dế chọi' của Bồ Tùng Linh thuộc thể loại gì? Tóm tắt nội dung chính.",
    
    "Tác giả Nguyễn Đình Chiểu ngoài Lục Vân Tiên còn có tác phẩm nào nổi tiếng?",
    
    "Trình bày hoàn cảnh sáng tác bài thơ Mùa xuân nho nhỏ của Thanh Hải.",

    # ====== DẠNG 4: TRUY VẤN LIÊN BÀI / TỔNG HỢP NHIỀU NGUỒN ======
    "Những bài thơ nào trong chương trình Ngữ văn 9 viết về tình cảm gia đình?",
    
    "Các văn bản thông tin trong SGK Ngữ văn 9 tập 1 nói về những di tích lịch sử nào?",
    
    "Nhân vật lí tưởng trong truyện cổ tích thần kì thường được kết thúc như thế nào? Lấy ví dụ từ các truyện đã học.",
    
    "Những tác phẩm nào viết về thân phận người phụ nữ trong xã hội phong kiến? So sánh số phận của họ.",
    
    "Hãy tìm các đoạn văn/khổ thơ miêu tả cảnh thiên nhiên trong các tác phẩm đã học.",

    # ====== DẠNG 5: CÂU HỎI KHÔNG CÓ TRONG DỮ LIỆU (TEST FALLBACK) ======
    "Tác giả Nguyễn Khoa Điềm có tác phẩm nào trong SGK Ngữ văn 9 không?",
    
    "Bài thơ Đồng chí của Chính Hữu có trong tập sách này không?",
    
    "Phân tích bài thơ Ánh trăng của Nguyễn Duy.",

    # ====== DẠNG 6: TRUY VẤN TRÍCH DẪN CHÍNH XÁC (TEST CHILD CHUNK) - TIẾP ======
    "Trong truyện Chuyện người con gái Nam Xương, Vũ Nương đã nói gì trước khi gieo mình xuống sông? Trích nguyên văn.",
    
    "Hãy tìm câu thơ miêu tả cảnh Thuỷ Tinh nổi giận trong bài Sơn Tinh, Thuỷ Tinh.",
    
    "Đoạn nào trong bài Vẻ đẹp của Sông Đà miêu tả màu nước sông Đà vào mùa xuân và mùa thu?",
    
    "Trong bài Dế chọi, người vợ đã khuyên Thành Danh điều gì khi anh định tự tử? Trích lời khuyên đó.",
    
    "Tìm câu thơ trong bài Quê hương miêu tả làn da của người dân chài.",
    # 1. Test Web Search / Kiến thức ngoài sách (Ngắn, thiếu chủ ngữ)
    "biết bài dế chọi không?",
    
    # 2. Test chống ảo giác (Bẫy sai khối lớp - STTT là của lớp 6)
    "lớp 9 có bài nào về sơn tinh thuỷ tinh không?",
    
    # 3. Test truy xuất chính xác (Yêu cầu hành động cộc lốc)
    "đọc 2 câu đầu bài đồng chí nghe thử.",
    
    # 4. Test Query siêu dữ liệu (Metadata filter nhanh)
    "sách này có bài nào của nguyễn du không?",
    
    # 5. Test tìm kiếm ngữ nghĩa mờ (Không nhớ tên bài, không nhớ tác giả)
    "có bài nào viết về bộ đội không nhỉ?"
]

print("🚀 BẮT ĐẦU TEST RETRIEVER - SGK NGỮ VĂN LỚP 9\n" + "="*70)

for i, q in enumerate(queries, 1):
    print(f"\n🔹 Test {i}/33: {q}")
    out = retrieve(q, verbose=True)
    
    print(f"   Pipeline → {out['pipeline']}")
    print(f"   Intent   → {out['intent']}")
    
    if not out["results"]:
        print("   ❌ Không tìm thấy kết quả nào!")
        continue
    
    # In tất cả kết quả (không chỉ lấy [0])
    for idx, r in enumerate(out["results"], 1):
        print(f"   📌 Kết quả {idx}:")
        
        if out["intent"] == "author_info":
            print(f"      • Tác giả   : {r.get('ten_tac_gia')}")
            print(f"      • Quê quán  : {r.get('que_quan')}")
            print(f"      • Phong cách: {r.get('phong_cach', '')[:100]}...")
        elif out["intent"] == "metadata_list":
            print(f"      • Tên bài   : {r.get('ten_bai')}")
            print(f"      • Tác giả   : {r.get('tac_gia')}")
            print(f"      • Thể loại  : {r.get('the_loai')}")
        elif out["intent"] == "hoan_canh_info":
            print(f"      • Tên bài   : {r.get('ten_bai')}")
            print(f"      • Chi tiết  : {r.get('hoan_canh', '')[:200]}...")
        else:
            print(f"      • Tên bài   : {r.get('ten_bai')}")
            print(f"      • Tác giả   : {r.get('tac_gia')}")
            print(f"      • Work ID   : {r.get('work_id')}")
            if out["intent"] == "semantic_search":
                print(f"      • Matched chunk : {r.get('matched_chunk', '')[:100]}...")
                print(f"      • Rerank score  : {r.get('rerank_score', 'N/A')}")
            elif out["intent"] == "exact_display":
                print(f"      • Full text length : {len(r.get('full_text', '')):,} ký tự")
        
        if idx < len(out["results"]):
            print("      ────────────────────────────────")

    print("-" * 70)