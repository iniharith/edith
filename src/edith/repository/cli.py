from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from edith.config import Settings
from edith.runtime import approved_workspace, build_repository_index


def main() -> None:
    parser = argparse.ArgumentParser(description="EDITH local repository index")
    parser.add_argument("command", choices=("map", "search", "symbols", "summary"))
    parser.add_argument("query", nargs="?", default="")
    parser.add_argument("--workspace", default=str(Path.cwd()))
    parser.add_argument("--limit", type=int, default=10)
    args = parser.parse_args()
    settings = Settings.from_env()
    workspace = approved_workspace(args.workspace, settings.allowed_workspaces)
    index = build_repository_index(settings, workspace)

    output: Any
    if args.command == "map":
        output = {
            "refresh": json.loads(index.serialize(index.refresh())),
            "summary": index.summary(),
        }
    elif args.command == "search":
        output = index.search(args.query, args.limit)
    elif args.command == "symbols":
        output = index.find_symbols(args.query, args.limit)
    else:
        output = index.summary()
    print(json.dumps(output, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
