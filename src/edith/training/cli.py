from __future__ import annotations

import argparse
import asyncio
import json
from dataclasses import asdict
from pathlib import Path

from edith.security import AuditLog
from edith.training.dataset import DatasetBuilder
from edith.training.evaluation import evaluate_student
from edith.training.launcher import create_lora_plan
from edith.training.pipeline import TrainingPipeline, load_task, load_teacher_output
from edith.training.promotion import AdapterStore
from edith.training.queue import ModelJobQueue
from edith.training.registry import ModelRegistry, ModelRole
from edith.training.review import HumanReviewQueue

ROOT = Path(__file__).resolve().parents[3]


def _services() -> tuple[ModelRegistry, ModelJobQueue]:
    registry = ModelRegistry.load(ROOT / "models" / "registry.toml")
    queue = ModelJobQueue(registry, ROOT / "data" / "model-cache")
    return registry, queue


async def _demo(approve_synthetic: bool, version: str) -> int:
    registry, queue = _services()
    pipeline = TrainingPipeline(
        registry,
        queue,
        HumanReviewQueue(ROOT / "data" / "human-review.jsonl"),
        AuditLog(ROOT / "data" / "audit.jsonl"),
    )
    records = []
    task_dir = ROOT / "evaluations" / "coding" / "tasks"
    for task_path in sorted(task_dir.glob("*.json")):
        name = task_path.stem
        teacher_path = ROOT / "training" / "datasets" / "manual" / f"{name}.teacher.json"
        if not teacher_path.exists():
            continue
        task = load_task(task_path)
        teacher = load_teacher_output(teacher_path)
        records.append(
            await pipeline.process_manual_teacher_output(
                task, teacher, version, human_approval=approve_synthetic
            )
        )
    manifest = DatasetBuilder(ROOT / "training" / "datasets" / "generated", version).build(records)
    print(json.dumps({"records": [record.final_label for record in records], **manifest}, indent=2))
    return 0


async def _evaluate(student: str, task_name: str) -> int:
    _, queue = _services()
    task = load_task(ROOT / "evaluations" / "coding" / "tasks" / f"{task_name}.json")
    result = await evaluate_student(queue, student, task)
    report_dir = ROOT / "evaluations" / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    report = asdict(result)
    (report_dir / f"{student}-{task.id}.json").write_text(
        json.dumps(report, indent=2, sort_keys=True), encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return 0 if result.passed else 2


async def _generate_candidates(task_name: str, teachers: list[str], output: Path) -> int:
    registry, queue = _services()
    pipeline = TrainingPipeline(
        registry,
        queue,
        HumanReviewQueue(ROOT / "data" / "human-review.jsonl"),
        AuditLog(ROOT / "data" / "audit.jsonl"),
    )
    task = load_task(ROOT / "evaluations" / "coding" / "tasks" / f"{task_name}.json")
    candidates = await pipeline.generate_teacher_candidates(task, teachers)
    payload = {
        "schema_version": 1,
        "task_id": task.id,
        "candidates": candidates,
        "approved": False,
        "training_eligible": False,
        "limitation": "Candidates require manual import, sandbox verification, and human approval.",
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="EDITH multi-model training pipeline")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("registry", help="list configured models")
    demo = subparsers.add_parser("demo", help="verify manual teacher fixtures and build data")
    demo.add_argument("--approve-synthetic", action="store_true")
    demo.add_argument("--version", default="v0.1.0")
    train = subparsers.add_parser("train-dry-run", help="print a non-executing QLoRA plan")
    train.add_argument("--version", default="v0.1.0")
    train.add_argument("--adapter", default="coding-v0.1.0")
    evaluate = subparsers.add_parser("evaluate", help="run a held-out student evaluation")
    evaluate.add_argument("--student", default="edith")
    evaluate.add_argument("--task", default="clamp")
    candidates = subparsers.add_parser(
        "generate-candidates", help="generate untrusted observable teacher candidates"
    )
    candidates.add_argument("--task", required=True)
    candidates.add_argument("--teacher", action="append", required=True)
    candidates.add_argument("--output", type=Path, required=True)
    promote = subparsers.add_parser(
        "promote", help="promote an adapter only after held-out improvement"
    )
    promote.add_argument("--adapter-dir", type=Path, required=True)
    promote.add_argument("--adapter", required=True)
    promote.add_argument("--baseline-report", type=Path, required=True)
    promote.add_argument("--candidate-report", type=Path, required=True)
    promote.add_argument("--store", type=Path, default=ROOT / "models" / "adapters")
    rollback = subparsers.add_parser("rollback", help="restore the previous promoted adapter")
    rollback.add_argument("--store", type=Path, default=ROOT / "models" / "adapters")
    args = parser.parse_args()

    if args.command == "registry":
        registry, _ = _services()
        print(registry.document.model_dump_json(indent=2))
        return
    if args.command == "demo":
        raise SystemExit(asyncio.run(_demo(args.approve_synthetic, args.version)))
    if args.command == "evaluate":
        raise SystemExit(asyncio.run(_evaluate(args.student, args.task)))
    if args.command == "generate-candidates":
        raise SystemExit(asyncio.run(_generate_candidates(args.task, args.teacher, args.output)))
    if args.command == "promote":
        decision = AdapterStore(args.store).promote(
            args.adapter_dir, args.adapter, args.baseline_report, args.candidate_report
        )
        print(json.dumps(asdict(decision), indent=2))
        raise SystemExit(0 if decision.promoted else 2)
    if args.command == "rollback":
        print(json.dumps(AdapterStore(args.store).rollback(), indent=2))
        return
    registry, _ = _services()
    students = registry.by_role(ModelRole.STUDENT)
    plan = create_lora_plan(
        students[0],
        ROOT / "training" / "datasets" / "generated" / args.version,
        args.adapter,
        ROOT / "models" / "adapters" / args.adapter,
    )
    payload = asdict(plan)
    payload["command"] = list(plan.command)
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
