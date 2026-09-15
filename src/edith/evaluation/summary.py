from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class EvaluationItem:
    report: str
    model: str
    passed: int
    total: int
    ratio: float
    gate_passed: bool


def _item(report_name: str, data: dict[str, Any], suffix: str = "") -> EvaluationItem:
    model = str(data.get("model", suffix or report_name))
    passed = int(data.get("fixtures_passed", int(bool(data.get("passed")))))
    total = int(data.get("fixtures_total", 1))
    ratio = passed / total if total else 0.0
    return EvaluationItem(report_name, model, passed, total, ratio, total > 0 and passed == total)


def summarize_reports(report_dir: Path) -> dict[str, Any]:
    """Aggregate heterogeneous evaluation reports without treating missing reports as passes."""
    items: list[EvaluationItem] = []
    for path in sorted(report_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        candidates = data.get("candidates")
        if isinstance(candidates, list):
            for candidate in candidates:
                if isinstance(candidate, dict):
                    items.append(_item(path.name, candidate, str(candidate.get("name", ""))))
        else:
            items.append(_item(path.name, data))
    return {
        "schema_version": 1,
        "reports": [asdict(item) for item in items],
        "report_count": len(items),
        "all_gates_passed": bool(items) and all(item.gate_passed for item in items),
        "limitation": (
            "This is a report inventory and fixed pass-count summary. It is not a broad quality "
            "or AGI evaluation and does not infer quality from missing reports."
        ),
    }
