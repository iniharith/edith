import json
from pathlib import Path

from edith.evaluation.summary import summarize_reports


def test_summary_expands_bakeoff_candidates_and_keeps_failures(tmp_path: Path) -> None:
    (tmp_path / "single.json").write_text(
        json.dumps({"model": "edith", "passed": False}), encoding="utf-8"
    )
    (tmp_path / "bakeoff.json").write_text(
        json.dumps(
            {
                "candidates": [
                    {"name": "student-a", "fixtures_passed": 2, "fixtures_total": 2},
                    {"name": "student-b", "fixtures_passed": 1, "fixtures_total": 2},
                ]
            }
        ),
        encoding="utf-8",
    )
    summary = summarize_reports(tmp_path)
    assert summary["report_count"] == 3
    assert not summary["all_gates_passed"]
    assert any(item["model"] == "student-a" and item["gate_passed"] for item in summary["reports"])
