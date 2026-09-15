from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from edith.config import Settings
from edith.memory.crypto import WindowsDataProtector
from edith.memory.personal import PersonalMemoryStore
from edith.retrieval import OnnxMultilingualEmbedder
from edith.runtime import approved_workspace


def _store(settings: Settings) -> PersonalMemoryStore:
    embedder = OnnxMultilingualEmbedder(
        settings.embedding_model_path, settings.embedding_manifest_path
    )
    return PersonalMemoryStore(
        settings.data_dir / "personal-memory.db", WindowsDataProtector(), embedder
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="EDITH encrypted personal memory controls")
    parser.add_argument("action", choices=("add", "list", "correct", "delete", "export", "status"))
    parser.add_argument("value", nargs="?", default="")
    parser.add_argument("--text", default="")
    parser.add_argument(
        "--kind", default="preference", choices=("preference", "fact", "instruction")
    )
    parser.add_argument("--scope", default="global", choices=("global", "workspace"))
    parser.add_argument("--workspace", default=str(Path.cwd()))
    parser.add_argument("--output", default="edith-personal-memory.jsonl")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--confirm-delete", action="store_true")
    args = parser.parse_args()
    settings = Settings.from_env()
    store = _store(settings)

    workspace = None
    if args.scope == "workspace" or args.action in {"list", "export"}:
        workspace = approved_workspace(args.workspace, settings.allowed_workspaces)
    if args.action == "add":
        text = args.text or args.value
        result = store.add(text, args.kind, args.scope, workspace)
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    elif args.action == "correct":
        if not args.value or not args.text:
            parser.error("correct requires a memory ID and --text")
        print(
            json.dumps(asdict(store.correct(args.value, args.text)), ensure_ascii=False, indent=2)
        )
    elif args.action == "delete":
        if not args.all and not args.value:
            parser.error("delete requires a memory ID or --all")
        if args.all and not args.confirm_delete:
            parser.error("delete --all requires --confirm-delete")
        print(
            f"Deleted {store.delete(None if args.all else args.value)} personal memory record(s)."
        )
    elif args.action == "export":
        assert workspace is not None
        output = (workspace / args.output).resolve()
        if not output.is_relative_to(workspace):
            parser.error("Memory export must remain inside the approved workspace")
        print(f"Exported {store.export(output, workspace)} record(s) to {output}.")
    elif args.action == "list":
        print(
            json.dumps(
                [asdict(memory) for memory in store.list(workspace)],
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(
            json.dumps(
                {
                    "database": str(store.database),
                    "encryption": "Windows DPAPI current-user",
                    "embedding_model": store.embedder.model_id,
                    "training_eligible": False,
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    main()
