from pathlib import Path

import pytest

from edith.security import AuditLog
from edith.training.dataset import DatasetBuilder
from edith.training.launcher import create_lora_plan
from edith.training.pipeline import TrainingPipeline, load_task, load_teacher_output
from edith.training.queue import ModelJobQueue
from edith.training.registry import ModelRegistry, ModelRole
from edith.training.review import HumanReviewQueue

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.asyncio
async def test_verified_manual_teacher_data_builds_dataset(tmp_path: Path) -> None:
    registry = ModelRegistry.load(ROOT / "models" / "registry.toml")
    queue = ModelJobQueue(registry, tmp_path / "cache")
    pipeline = TrainingPipeline(
        registry,
        queue,
        HumanReviewQueue(tmp_path / "review.jsonl"),
        AuditLog(tmp_path / "audit.jsonl"),
    )
    task = load_task(ROOT / "evaluations" / "coding" / "tasks" / "add.json")
    candidate = load_teacher_output(ROOT / "training" / "datasets" / "manual" / "add.teacher.json")
    record = await pipeline.process_manual_teacher_output(
        task, candidate, "test-v1", human_approval=True
    )
    assert record.final_label == "accepted"
    assert record.test_results[0].exit_code == 0
    assert record.agreement_rate == 1
    manifest = DatasetBuilder(tmp_path / "datasets", "test-v1").build([record])
    assert manifest["counts"]["train"] == 1
    student = registry.by_role(ModelRole.STUDENT)[0]
    plan = create_lora_plan(student, tmp_path / "datasets" / "test-v1", "coding", tmp_path)
    assert plan.dry_run
    assert "qlora" in plan.command


def test_standalone_student_has_a_trainable_checkpoint_configuration() -> None:
    student = ModelRegistry.load(ROOT / "models" / "registry.toml").get("edith")
    assert student.provider == "standalone_torch"
    assert student.model_path.endswith("checkpoint.pt")


@pytest.mark.asyncio
async def test_unapproved_data_goes_to_review_not_training(tmp_path: Path) -> None:
    registry = ModelRegistry.load(ROOT / "models" / "registry.toml")
    review = HumanReviewQueue(tmp_path / "review.jsonl")
    pipeline = TrainingPipeline(
        registry,
        ModelJobQueue(registry, tmp_path / "cache"),
        review,
        AuditLog(tmp_path / "audit.jsonl"),
    )
    task = load_task(ROOT / "evaluations" / "coding" / "tasks" / "add.json")
    candidate = load_teacher_output(ROOT / "training" / "datasets" / "manual" / "add.teacher.json")
    record = await pipeline.process_manual_teacher_output(
        task, candidate, "test-v1", human_approval=False
    )
    assert record.final_label == "uncertain"
    assert len(review.list()) == 1
    manifest = DatasetBuilder(tmp_path / "datasets", "test-v1").build([record])
    assert manifest["counts"]["train"] == 0
