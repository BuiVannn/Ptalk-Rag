import asyncio
from core.query_processor import process_query
from Scripts.retriever import retrieve
from core.answer_generator import generate_answer_full

async def main():
    queries = [
        "đọc 2 câu đầu bài đồng chí nghe thử.",
        "sách này có bài nào của nguyễn du không?",
        "lớp 9 có bài nào về sơn tinh thuỷ tinh không?",
        "biết bài dế chọi không?"
    ]
    
    for q in queries:
        print("==="*10)
        print(f"QUERY: {q}")
        
        proc = await process_query(q)
        ret = retrieve(proc['cleaned'], proc['enriched'], verbose=True)
        ans = await generate_answer_full(q, ret['results'])
        print(f"ANSWER:\n{ans}\n")

if __name__ == "__main__":
    asyncio.run(main())
