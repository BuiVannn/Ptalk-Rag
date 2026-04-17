"""
Interactive CLI to test RealtimeLLMHandler.

Usage:
  python test_llm_cli.py
  python test_llm_cli.py --stream
  python test_llm_cli.py --verbose
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# Ensure the project root is in sys.path so local imports work.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

load_dotenv(Path(__file__).resolve().parent / ".env")

from llm_handler import RealtimeLLMHandler

EXIT_COMMANDS = {"exit", "quit", "q"}


async def _run_once_full(handler: RealtimeLLMHandler, question: str) -> None:
    result = await handler.process_full(question)
    route = result.get("route", {})

    print("\n[RESULT]")
    print(f"cleaned     : {result.get('query_info', {}).get('cleaned')}")
    print(f"enriched    : {result.get('query_info', {}).get('enriched')}")
    print(f"intent      : {result.get('query_info', {}).get('intent')}")
    print(f"needs_web   : {result.get('query_info', {}).get('needs_web')}")
    print(f"strategy    : {route.get('strategy')}")
    print(f"mode        : {result.get('mode')}")
    print(f"rag_results : {result.get('rag_results')}")
    print(f"web_results : {result.get('web_results')}")
    print(f"latency_ms  : {result.get('latency_ms', 0):.0f}")
    print(f"answer      : {result.get('answer')}")


async def _run_once_stream(handler: RealtimeLLMHandler, question: str) -> None:
    print("\n[STREAM]")
    print("answer      : ", end="", flush=True)
    async for token in handler.process_stream(question):
        print(token, end="", flush=True)
    print("\n")


async def main(args: argparse.Namespace) -> None:
    if not os.getenv("OPENAI_API_KEY"):
        print("ERROR: OPENAI_API_KEY is missing. Please set it in .env")
        return

    handler = RealtimeLLMHandler(verbose=args.verbose)

    print("Interactive LLM test is ready.")
    print("Type your question, or type 'exit' to quit.")

    while True:
        try:
            question = input("\nYou> ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nBye.")
            break

        if not question:
            continue

        if question.lower() in EXIT_COMMANDS:
            print("Bye.")
            break

        if args.stream:
            await _run_once_stream(handler, question)
        else:
            await _run_once_full(handler, question)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Interactive tester for RealtimeLLMHandler")
    parser.add_argument(
        "--stream",
        action="store_true",
        help="Use streaming answer mode",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose pipeline logs",
    )

    asyncio.run(main(parser.parse_args()))
