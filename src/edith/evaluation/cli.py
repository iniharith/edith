from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
from typing import Literal

from edith.config import Settings
from edith.evaluation.bilingual import evaluate_bilingual_suite, serialize_report
from edith.model import Gemma4LocalModelClient
from edith.runtime import build_model

ROOT = Path(__file__).resolve().parents[3]


async def _run(
    track: Literal["reference", "live"],
    output: Path,
    gemma_base: Path | None = None,
    adapter: Path | None = None,
    no_adapter: bool = False,
    fixtures: Path | None = None,
) -> int:
    if (adapter is not None or no_adapter) and gemma_base is None:
        raise ValueError("Adapter selection requires --gemma-base")
    if adapter is not None and no_adapter:
        raise ValueError("Choose either --adapter or --no-adapter")
    if gemma_base is not None and (track != "live" or (adapter is None and not no_adapter)):
        raise ValueError("--gemma-base requires --track live and --adapter or --no-adapter")
    model = None
    if track == "live":
        model = (
            Gemma4LocalModelClient(gemma_base, adapter)
            if gemma_base is not None
            else build_model(Settings.from_env())
        )
    fixtures = fixtures or ROOT / "evaluations" / "bilingual" / "v1" / "fixtures.jsonl"
    report = await evaluate_bilingual_suite(fixtures, track, model)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(serialize_report(report), encoding="utf-8")
    print(serialize_report(report))
    return 0 if report.passed else 2


def main() -> None:
    parser = argparse.ArgumentParser(description="EDITH bilingual synthetic evaluation")
    parser.add_argument("--track", choices=("reference", "live"), default="reference")
    parser.add_argument("--output", default="")
    parser.add_argument("--fixtures", type=Path, help="Versioned evaluation fixture file")
    parser.add_argument("--gemma-base", type=Path, help="Explicit local base for live evaluation")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--adapter", type=Path, help="Local candidate adapter to evaluate")
    selection.add_argument("--no-adapter", action="store_true", help="Evaluate the plain base")
    args = parser.parse_args()
    default = ROOT / "evaluations" / "reports" / f"bilingual-v1-{args.track}.json"
    raise SystemExit(
        asyncio.run(
            _run(
                args.track,
                Path(args.output).resolve() if args.output else default,
                args.gemma_base,
                args.adapter,
                args.no_adapter,
                args.fixtures,
            )
        )
    )


if __name__ == "__main__":
    main()
