"""Build the v0.17.0 candidate corpus from retained behavior and verified coding steps.

The retained corpus is the exact training input used by edith-v0.21. The added
records are the 84 compact action targets from locally executed coding
trajectories. This builder only prepares data; it does not train or promote an
adapter.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from edith.training.action_data import action_conversation

ROOT = Path(__file__).resolve().parents[2]
RETAINED = ROOT / "training/datasets/generated/v0.16.5/train.jsonl"
TRAJECTORIES = ROOT / "training/datasets/drafts/verified-trajectories-v3/train.jsonl"
OUTPUT = ROOT / "training/datasets/generated/v0.17.0"
RETAINED_COUNT = 675
TRAJECTORY_OFFSET = 716
TRAJECTORY_COUNT = 84
AUTHORIZATION = "User explicitly requested continued EDITH training on 2026-09-09"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def _evaluation_prompts() -> set[str]:
    prompts: set[str] = set()
    for path in (ROOT / "evaluations").rglob("*.jsonl"):
        for row in _load_jsonl(path):
            for key in ("prompt", "task"):
                value = row.get(key)
                if isinstance(value, str) and value.strip():
                    prompts.add(value.strip().casefold())
    return prompts


def _target_name(row: dict[str, Any]) -> str:
    action = json.loads(row["messages"][-1]["content"])
    if action.get("type") == "tool":
        return str(action["name"])
    return str(action["type"])


def main() -> None:
    if OUTPUT.exists():
        raise ValueError(f"Dataset already exists; choose a new version: {OUTPUT}")

    retained = _load_jsonl(RETAINED)
    source_rows = _load_jsonl(TRAJECTORIES)
    additions = source_rows[TRAJECTORY_OFFSET:]
    if len(retained) != RETAINED_COUNT:
        raise ValueError(f"Expected {RETAINED_COUNT} retained rows, found {len(retained)}")
    if len(additions) != TRAJECTORY_COUNT:
        raise ValueError(f"Expected {TRAJECTORY_COUNT} trajectory rows, found {len(additions)}")
    if any(row.get("category") != "verified_coding_trajectory" for row in additions):
        raise ValueError("The selected trajectory tail contains an unexpected category")

    rows = retained + additions
    for row in rows:
        action_conversation(row)

    forbidden = _evaluation_prompts()
    overlaps = sorted(
        {
            str(row.get("task", ""))
            for row in rows
            if str(row.get("task", "")).strip().casefold() in forbidden
        }
    )
    if overlaps:
        raise ValueError(f"Exact evaluation prompt overlap found: {overlaps}")

    OUTPUT.mkdir(parents=True, exist_ok=False)
    payload = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    train_path = OUTPUT / "train.jsonl"
    train_path.write_text(payload, encoding="utf-8")
    manifest = {
        "schema_version": 1,
        "dataset_version": "v0.17.0",
        "counts": {"train": len(rows)},
        "retained_records": len(retained),
        "new_records": len(additions),
        "human_approval_required": True,
        "individual_human_review": False,
        "training_authorization": AUTHORIZATION,
        "contains_hidden_chain_of_thought": False,
        "status": "prepared_requires_template_token_audit",
        "sha256": {"train.jsonl": _sha256(train_path)},
        "source_sha256_observed": {
            "training/datasets/generated/v0.16.5/train.jsonl": _sha256(RETAINED),
            "training/datasets/drafts/verified-trajectories-v3/train.jsonl": _sha256(
                TRAJECTORIES
            ),
        },
        "design": (
            "Exact v0.21 training corpus plus one copy of 84 action targets from "
            "12 locally executed English, Malay, and mixed-language coding workflows"
        ),
        "new_target_actions": dict(Counter(_target_name(row) for row in additions)),
        "combined_target_actions": dict(Counter(_target_name(row) for row in rows)),
        "exact_evaluation_prompt_overlap": [],
        "retention_exact": retained == _load_jsonl(RETAINED),
        "limitation": (
            "Synthetic teacher trajectories were executed locally but were not "
            "individually human reviewed; exact prompt non-overlap does not prove "
            "semantic independence from development evaluations."
        ),
    }
    (OUTPUT / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
