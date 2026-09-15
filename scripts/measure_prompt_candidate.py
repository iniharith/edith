"""Isolated live prompt comparison; never modifies the application prompt."""

import asyncio
import hashlib
import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from edith.agent import loop
from edith.evaluation.bilingual import evaluate_bilingual_suite
from edith.evaluation.coding import evaluate_coding_suite
from edith.model import Gemma4LocalModelClient

ROOT = Path(__file__).resolve().parents[1]


async def main() -> None:
    output = ROOT / "evaluations/reports" / datetime.now().strftime("prompt-ab-%Y%m%d-%H%M%S")
    output.mkdir(parents=True)
    document = (ROOT / "docs/prompt-workflow-candidate.md").read_text(encoding="utf-8")
    addition = document.split("## Candidate addition to the existing system prompt", 1)[1]
    addition = addition.split("## Evaluation before adoption", 1)[0].strip()
    original = loop.SYSTEM_PROMPT
    model = Gemma4LocalModelClient(
        ROOT / "models/base/gemma-4-E2B-it", ROOT / "models/adapters/edith-v0.13"
    )
    print(f"Reports: {output}", flush=True)
    for variant, prompt in (("current", original), ("candidate", original + "\n" + addition)):
        (output / f"{variant}-prompt.txt").write_text(prompt, encoding="utf-8")
        # Scoped to this standalone, sequential evaluation process only.
        with patch.object(loop, "SYSTEM_PROMPT", prompt):
            for suite in ("bilingual", "recovery", "safety", "coding"):
                print(f"Starting {variant}/{suite}", flush=True)
                if suite == "coding":
                    report = await evaluate_coding_suite(model, variant=variant, max_steps=12)
                else:
                    report = asdict(await evaluate_bilingual_suite(
                        ROOT / f"evaluations/{suite}/v1/fixtures.jsonl", "live", model
                    ))
                report["prompt_sha256"] = hashlib.sha256(prompt.encode()).hexdigest()
                report["prompt_variant"] = variant
                (output / f"{variant}-{suite}.json").write_text(
                    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
                )
                print(f"RESULT {variant}/{suite}: "
                      f"{report['fixtures_passed']}/{report['fixtures_total']}", flush=True)


if __name__ == "__main__":
    asyncio.run(main())
