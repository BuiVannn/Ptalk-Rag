# fix_yaml.py
import re, os

FILES = [
    "raw/tho_ca.txt",
    "raw/tinh_da_nghia_banh_troi_nuoc.txt",
    "raw/ve_hinh_tuong_ba_tu.txt",
    "raw/y_nghia_van_chuong.txt"
]

def fix_yaml_frontmatter(filepath):
    if not os.path.exists(filepath):
        print(f"⚠️ Không tìm thấy: {filepath}")
        return

    with open(filepath, "r", encoding="utf-8") as f:
        content = f.read()

    # Tách block frontmatter
    yaml_match = re.match(r'^(---\n.*?---\n)', content, re.DOTALL)
    if not yaml_match:
        print(f"⚠️ Không có YAML block: {filepath}")
        return

    yaml_block = yaml_match.group(1)

    # Quote các value chứa ": " mà chưa có ngoặc
    def safe_quote(match):
        key, val = match.group(1), match.group(2).strip()
        if ":" in val and not val.startswith(('"', "'")):
            return f'{key}"{val}"\n'
        return match.group(0)

    fixed_block = re.sub(
        r'^([ \t]*[\w_]+:[ \t]*)(.+)$', 
        safe_quote, 
        yaml_block, 
        flags=re.MULTILINE
    )

    content = content.replace(yaml_block, fixed_block)
    with open(filepath, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"✅ Đã fix: {filepath}")

if __name__ == "__main__":
    for f in FILES:
        fix_yaml_frontmatter(f)
    print("\n🔄 Chạy lại: python Scripts/build_chunks.py")