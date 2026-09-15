from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from edith.security import contains_secret


def build_corpus(dataset_dir: Path, output_dir: Path, version: str) -> dict[str, Any]:
    """Build a standalone corpus from accepted observable JSONL records only."""
    output_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for split in ("train", "validation", "test"):
        path = dataset_dir / f"{split}.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("final_label") != "accepted" or not record.get("human_approval"):
                continue
            if record.get("concise_reasoning_summary", "") and contains_secret(
                str(record["concise_reasoning_summary"])
            ):
                raise ValueError("Secret-like content found in approved corpus input")
            records.append(record)
    if not records:
        raise ValueError("No approved observable records were found")

    seen: set[str] = set()
    lines: list[str] = []
    for record in records:
        observable = {
            "task": record.get("task", ""),
            "language": record.get("language", ""),
            "candidate_response": record.get("candidate_response", ""),
            "tool_calls": record.get("tool_calls", []),
            "patch": record.get("patch", ""),
            "test_commands": record.get("test_commands", []),
            "test_results": record.get("test_results", []),
            "final_label": "accepted",
        }
        text = json.dumps(observable, ensure_ascii=False, sort_keys=True)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if digest not in seen:
            seen.add(digest)
            lines.append(text)
    corpus = output_dir / "corpus.jsonl"
    corpus.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
    manifest = {
        "schema_version": 1,
        "dataset_version": version,
        "records": len(lines),
        "source_dataset": str(dataset_dir),
        "corpus_sha256": hashlib.sha256(corpus.read_bytes()).hexdigest(),
        "contains_hidden_chain_of_thought": False,
        "approved_only": True,
        "standalone_model": "edith",
    }
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
    )
    return manifest
