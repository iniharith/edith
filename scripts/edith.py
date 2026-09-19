"""Local deterministic EDITH CLI. A live web provider can be injected by an application."""
from edith.runtime.service import EdithRuntime

def main() -> None:
    print("EDITH V2 deterministic prototype. Type 'exit' to quit.")
    runtime = EdithRuntime()
    while True:
        try:
            user_input = input("you> ")
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if user_input.strip().lower() in {"exit", "quit"}:
            break
        print(f"edith> {runtime.handle(user_input).final_response}")

if __name__ == "__main__":
    main()
