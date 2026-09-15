from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from edith.training.records import TrainingRecord


class DatasetBuilder:
    def __init__(self, root: Path, version: str) -> None:
        self.root = root / version
        self.version = version

    def build(self, records: Iterable[TrainingRecord]) -> dict[str, Any]:
        accepted = [record for record in records if record.final_label == "accepted"]
        if any(not record.human_approval for record in accepted):
            raise ValueError("Accepted records require explicit human approval")
        hashes: set[str] = set()
        unique: list[TrainingRecord] = []
        for record in accepted:
            digest = hashlib.sha256(
                (record.task + record.patch + record.candidate_response).encode("utf-8")
            ).hexdigest()
            if digest not in hashes:
                hashes.add(digest)
                unique.append(record)
        self.root.mkdir(parents=True, exist_ok=True)
        counts: dict[str, int] = {"train": 0, "validation": 0, "test": 0}
        files: dict[str, str] = {}
        for split in counts:
            path = self.root / f"{split}.jsonl"
            selected = [record for record in unique if record.split == split]
            text = "".join(record.model_dump_json(exclude_none=True) + "\n" for record in selected)
            path.write_text(text, encoding="utf-8", newline="")
            counts[split] = len(selected)
            files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest = {
            "schema_version": 1,
            "dataset_version": self.version,
            "created_at": datetime.now(UTC).isoformat(),
            "counts": counts,
            "sha256": files,
            "contains_hidden_chain_of_thought": False,
            "human_approval_required": True,
        }
        (self.root / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
        )
        return manifest
