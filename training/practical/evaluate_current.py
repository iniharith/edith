"""Run both frozen bilingual suites for one explicitly selected local variant."""

from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path

from edith.evaluation.bilingual import evaluate_bilingual_suite, serialize_report
from edith.model.gemma4 import Gemma4LocalModelClient


async def run(variant: str) -> None:
    adapters = {
        "base": None,
        "v01": Path("models/adapters/edith-gemma4-e2b-v0.1"),
        "v05": Path("models/adapters/edith-v0.5"),
        "v06": Path("models/adapters/edith-v0.6"),
        "v07": Path("models/adapters/edith-v0.7"),
        "v08": Path("models/adapters/edith-v0.8"),
        "v09": Path("models/adapters/edith-v0.9"),
        "v10": Path("models/adapters/edith-v0.10"),
        "v10c1": Path("models/adapters/edith-v0.10/checkpoint-69"),
        "v10c2": Path("models/adapters/edith-v0.10/checkpoint-138"),
        "v11": Path("models/adapters/edith-v0.11"),
        "v12": Path("models/adapters/edith-v0.12"),
        "v13": Path("models/adapters/edith-v0.13"),
    }
    model = Gemma4LocalModelClient(Path("models/base/gemma-4-E2B-it"), adapters[variant])
    suffix = "192" if os.getenv("EDITH_GEMMA_MAX_TOKENS") == "192" else "512"
    for version in ("v1", "v2"):
        fixtures = Path(f"evaluations/bilingual/{version}/fixtures.jsonl")
        report = await evaluate_bilingual_suite(fixtures, "live", model)
        output = Path(f"evaluations/reports/{variant}-matched-{version}-20260907-{suffix}.json")
        output.write_text(serialize_report(report), encoding="utf-8")
        print(serialize_report(report), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("variant", choices=("base", "v01", "v05", "v06", "v07", "v08", "v09", "v10", "v10c1", "v10c2", "v11", "v12", "v13"))
    asyncio.run(run(parser.parse_args().variant))
