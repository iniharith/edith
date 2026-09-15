from __future__ import annotations

import json
from pathlib import Path

from edith.training.records import TrainingRecord


class HumanReviewQueue:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def enqueue(self, record: TrainingRecord) -> None:
        with self.path.open("a", encoding="utf-8", newline="") as handle:
            handle.write(record.model_dump_json() + "\n")

    def list(self) -> list[dict[str, object]]:
        if not self.path.exists():
            return []
        return [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]
