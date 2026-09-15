from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from edith.training.registry import ModelEntry, ModelRole


@dataclass(frozen=True, slots=True)
class TrainingPlan:
    command: tuple[str, ...]
    student: str
    dataset: str
    adapter: str
    dry_run: bool


def create_lora_plan(
    student: ModelEntry, dataset_dir: Path, adapter: str, output_dir: Path
) -> TrainingPlan:
    if student.role != ModelRole.STUDENT:
        raise ValueError("Only the registered student model may be fine-tuned")
    manifest = dataset_dir / "manifest.json"
    if not manifest.exists():
        raise ValueError("Dataset manifest is missing")
    data = json.loads(manifest.read_text(encoding="utf-8"))
    if not data.get("human_approval_required") or data.get("counts", {}).get("train", 0) < 1:
        raise ValueError("Training requires at least one approved training record")
    command = (
        "python",
        "-m",
        "edith.training.train_lora",
        "--student",
        student.name,
        "--dataset",
        str(dataset_dir),
        "--adapter",
        adapter,
        "--output",
        str(output_dir),
        "--method",
        "qlora",
        "--sequence-length",
        "1024",
        "--batch-size",
        "1",
        "--gradient-accumulation",
        "16",
        "--gradient-checkpointing",
    )
    return TrainingPlan(command, student.name, str(dataset_dir), adapter, True)
