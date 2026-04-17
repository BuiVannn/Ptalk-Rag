import asyncio
from core.query_processor import process_query

async def main():
    queries = [
        "đọc 2 câu đầu bài đồng chí nghe thử.",
        "sách này có bài nào của nguyễn du không?",
        "lớp 9 có bài nào về sơn tinh thuỷ tinh không?",
        "biết bài dế chọi không?",
        "có bài nào viết về bộ đội không nhỉ?"
    ]
    for q in queries:
        res = await process_query(q)
        print(f"Q: {q}\nRes: {res}\n")

if __name__ == "__main__":
    asyncio.run(main())
