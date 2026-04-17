import os

# =============================================
# CHỈNH PATH NÀY THEO MÁY CỦA BẠN
BASE_PATH = "/Users/buivan/Documents/Ptalk_Rag/Raw"
# =============================================

WORKS = [
    # (slug, ten_bai, tac_gia, the_loai, so_bai, trang)
    ("que_huong",                       "Quê hương",                                              "Tế Hanh",                          "thơ",              1, 12),
    ("bep_lua",                         "Bếp lửa",                                                "Bằng Việt",                        "thơ",              1, 15),
    ("ve_dep_cua_song_da",              "Vẻ đẹp của Sông Đà",                                     "Nguyễn Tuân",                      "tùy bút",          1, 18),
    ("mua_xuan_nho_nho",               "Mùa xuân nho nhỏ",                                       "Thanh Hải",                        "thơ",              1, 22),
    ("ve_hinh_tuong_ba_tu",            "Về hình tượng bà Tú trong bài Thương vợ",                "Chu Văn Sơn",                      "nghị luận",        2, 33),
    ("y_nghia_van_chuong",             "Ý nghĩa văn chương",                                     "Hoài Thanh",                       "nghị luận",        2, 37),
    ("tho_ca",                          "Thơ ca",                                                 "Ra-xun Gam-da-tốp",                "nghị luận",        2, 40),
    ("tinh_da_nghia_banh_troi_nuoc",   "Tính đa nghĩa trong bài thơ Bánh trôi nước",             "Vũ Dương Quỹ",                     "nghị luận",        2, 43),
    ("vuon_quoc_gia_cuc_phuong",       "Vườn Quốc gia Cúc Phương",                               "Đào Thị Luyến, Hoàng Trà My, Hoàng Lan Anh", "thông tin", 3, 59),
    ("ngo_mon",                         "Ngọ Môn",                                                "Lê Đình Phúc",                     "thông tin",        3, 64),
    ("hoang_thanh_thang_long_unesco",  "Nhiều giá trị khảo cổ từ Hoàng thành Thăng Long cần được UNESCO công nhận", "Nguyễn Thu Hà", "thông tin",       3, 68),
    ("cot_co_thu_ngu",                 "Cột cờ Thủ Ngữ – di tích cổ bên sông Sài Gòn",          "Ngô Nam",                          "thông tin",        3, 73),
    ("chuyen_nguoi_con_gai_nam_xuong", "Chuyện người con gái Nam Xương",                         "Nguyễn Dữ",                        "truyện truyền kì", 4, 89),
    ("truyen_la_nha_thuyen_chai",      "Truyện lạ nhà thuyền chài",                              "Lê Thánh Tông",                    "truyện truyền kì", 4, 96),
    ("son_tinh_thuy_tinh",             "Sơn Tinh, Thuỷ Tinh",                                    "Nguyễn Nhược Pháp",                "thơ",              4, 105),
    ("de_choi",                         "Dế chọi",                                                "Bồ Tùng Linh",                     "truyện truyền kì", 4, 110),
    ("luc_van_tien_cuu_kieu_nguyet_nga","Lục Vân Tiên cứu Kiều Nguyệt Nga",                      "Nguyễn Đình Chiểu",                "truyện thơ Nôm",   5, 126),
    ("thuy_kieu_bao_an_bao_oan",       "Thuý Kiều báo ân, báo oán",                              "Nguyễn Du",                        "truyện thơ Nôm",   5, 131),
    ("nhan_vat_li_tuong_truyen_co_tich","Nhân vật lí tưởng trong kết thúc của truyện cổ tích thần kì", "Bùi Mạnh Nhi, Nguyễn Tấn Phát", "nghị luận",   5, 136),
    ("tieng_dan_giai_oan",             "Tiếng đàn giải oan",                                     "Khuyết danh",                      "truyện thơ Nôm",   5, 139),
]

TEMPLATE = """\
---
id: {slug}
ten_bai: {ten_bai}
tac_gia: {tac_gia}
the_loai: {the_loai}
nam_sang_tac: 
hoan_canh: 
chu_de: 
giai_doan: 
lop: 9
tap: 1
so_bai: {so_bai}
page_ref: {trang}
---

"""

def create_raw_files(base_path: str):
    os.makedirs(base_path, exist_ok=True)
    created = []

    for slug, ten_bai, tac_gia, the_loai, so_bai, trang in WORKS:
        filepath = os.path.join(base_path, f"{slug}.txt")

        if os.path.exists(filepath):
            print(f"[SKIP] đã tồn tại: {slug}.txt")
            continue

        content = TEMPLATE.format(
            slug=slug,
            ten_bai=ten_bai,
            tac_gia=tac_gia,
            the_loai=the_loai,
            so_bai=so_bai,
            trang=trang
        )

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(content)

        created.append(slug)
        print(f"[OK] {slug}.txt")

    print(f"\n✅ Tạo xong {len(created)}/{len(WORKS)} file tại: {base_path}")

if __name__ == "__main__":
    create_raw_files(BASE_PATH)