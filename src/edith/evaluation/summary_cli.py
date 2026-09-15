from __future__ import annotations

import argparse
import json
from pathlib import Path

from edith.evaluation.summary import summarize_reports


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize EDITH evaluation reports")
    parser.add_argument(
        "--reports",
        type=Path,
        default=Path(__file__).resolve().parents[3] / "evaluations" / "reports",
    )
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    summary = summarize_reports(args.reports)
    text = json.dumps(summary, indent=2, sort_keys=True)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    raise SystemExit(0 if summary["all_gates_passed"] else 2)


if __name__ == "__main__":
    main()
