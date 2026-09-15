from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import cast


@dataclass(frozen=True, slots=True)
class PromotionDecision:
    promoted: bool
    reason: str
    baseline_passed: int
    candidate_passed: int


def _report_score(path: Path) -> tuple[int, int]:
    data = json.loads(path.read_text(encoding="utf-8"))
    passed = int(data.get("fixtures_passed", int(bool(data.get("passed")))))
    total = int(data.get("fixtures_total", 1))
    return passed, total


class AdapterStore:
    """File-backed adapter pointer with safe promotion and one-level rollback."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.pointer = self.root / "current.json"
        self.previous = self.root / "previous.json"

    def promote(
        self,
        adapter_dir: Path,
        adapter_name: str,
        baseline_report: Path,
        candidate_report: Path,
    ) -> PromotionDecision:
        baseline_passed, baseline_total = _report_score(baseline_report)
        candidate_passed, candidate_total = _report_score(candidate_report)
        if baseline_total != candidate_total:
            return PromotionDecision(
                False, "Reports use different suite sizes", baseline_passed, candidate_passed
            )
        if candidate_passed <= baseline_passed:
            return PromotionDecision(
                False,
                "Candidate did not improve held-out results",
                baseline_passed,
                candidate_passed,
            )
        if candidate_passed != candidate_total:
            return PromotionDecision(
                False,
                "Candidate must pass every held-out fixture (10/10 gate)",
                baseline_passed,
                candidate_passed,
            )
        if not adapter_dir.is_dir():
            return PromotionDecision(
                False, "Adapter artifact directory is missing", baseline_passed, candidate_passed
            )

        if self.pointer.exists():
            shutil.copy2(self.pointer, self.previous)
        manifest = {
            "adapter": adapter_name,
            "path": str(adapter_dir.resolve()),
            "promoted_at": datetime.now(UTC).isoformat(),
            "candidate_report_sha256": hashlib.sha256(candidate_report.read_bytes()).hexdigest(),
            "baseline_report_sha256": hashlib.sha256(baseline_report.read_bytes()).hexdigest(),
            "baseline_passed": baseline_passed,
            "candidate_passed": candidate_passed,
        }
        temporary = self.pointer.with_suffix(".tmp")
        temporary.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
        temporary.replace(self.pointer)
        return PromotionDecision(
            True, "Candidate improved held-out results", baseline_passed, candidate_passed
        )

    def rollback(self) -> dict[str, object]:
        if not self.previous.exists():
            raise ValueError("No previous adapter is available for rollback")
        self.previous.replace(self.pointer)
        value = json.loads(self.pointer.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError("Active adapter pointer is invalid")
        return cast(dict[str, object], value)
