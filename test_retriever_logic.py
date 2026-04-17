import asyncio
from core.query_processor import process_query
from Scripts.retriever import detect_intent, retrieve

async def main():
    q = "biết bài dế chọi không?"
    proc = await process_query(q)
    print("Cleaned:", proc['cleaned'])
    intent_info = detect_intent(proc['cleaned'])
    print("Intent Info:", intent_info)
    ret = retrieve(proc['cleaned'], proc['enriched'], verbose=True)
    print("RESULTS:")
    print(ret['results'])

if __name__ == "__main__":
    asyncio.run(main())
