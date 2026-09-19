"""Local EDITH CLI for deterministic prototype operations."""
import argparse
import os
from edith.memory.store import JsonlMemoryStore
from edith.runtime.service import EdithRuntime
from edith.web.http_provider import HttpSearchProvider
from edith.web.research import WebResearcher

def build_runtime() -> EdithRuntime:
    endpoint = os.getenv("EDITH_SEARCH_ENDPOINT", "")
    web = WebResearcher(HttpSearchProvider(endpoint=endpoint)) if endpoint else None
    return EdithRuntime(web=web, memory=JsonlMemoryStore(os.getenv("EDITH_MEMORY_DIR", "data/memory")))

def main() -> None:
    parser = argparse.ArgumentParser(prog="edith")
    subparsers = parser.add_subparsers(dest="command")
    ask = subparsers.add_parser("ask", help="run one deterministic task")
    ask.add_argument("prompt")
    subparsers.add_parser("chat", help="start interactive chat")
    args = parser.parse_args()
    runtime = build_runtime()
    if args.command == "ask":
        print(runtime.handle(args.prompt).final_response)
        return
    print("EDITH V2 deterministic prototype. Type 'exit' to quit.")
    while True:
        try:
            prompt = input("you> ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if prompt.strip().lower() in {"exit", "quit"}:
            return
        print(f"edith> {runtime.handle(prompt).final_response}")

if __name__ == "__main__":
    main()
