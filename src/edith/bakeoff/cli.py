from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from edith.bakeoff.runner import run_bakeoff, serialize
from edith.config import Settings

ROOT = Path(__file__).resolve().parents[3]


async def _run(candidates: list[str], output: Path) -> int:
    report = await run_bakeoff(
        Settings.from_env(),
        ROOT / "models" / "registry.toml",
        ROOT / "evaluations" / "bilingual" / "v1" / "fixtures.jsonl",
        candidates,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(serialize(report), encoding="utf-8")
    print(serialize(report))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="EDITH local offline model bake-off")
    parser.add_argument("--candidates", nargs="+", default=["edith", "qwen2.5-coder:3b"])
    parser.add_argument("--output", default="")
    args = parser.parse_args()
    output = (
        Path(args.output).resolve()
        if args.output
        else ROOT / "evaluations" / "reports" / "bakeoff-bilingual-v1.json"
    )
    raise SystemExit(asyncio.run(_run(args.candidates, output)))


if __name__ == "__main__":
    main()
