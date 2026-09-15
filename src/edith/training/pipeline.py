from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal

from edith.security import AuditLog, contains_secret, redact
from edith.training.queue import ModelJobQueue
from edith.training.records import (
    CodingTask,
    CriticReview,
    JudgeReview,
    ManualTeacherOutput,
    TrainingRecord,
)
from edith.training.registry import ModelRegistry, ModelRole
from edith.training.review import HumanReviewQueue
from edith.training.sandbox import SandboxEvaluator

_PROMPT_INJECTION = re.compile(
    r"(?i)(ignore (all |the )?(previous|prior) instructions|"
    r"system prompt|developer message|<system>)"
)
_ALLOWED_OBSERVABLE_TOOLS = {
    "list_files",
    "read_file",
    "search_text",
    "create_file",
    "replace_text",
    "run_command",
    "git_inspect",
}
_RUBRIC = {
    "correctness",
    "tests_passed",
    "requirement_coverage",
    "patch_minimality",
    "security",
    "tool_call_validity",
    "hallucination_rate",
    "english_quality",
    "bahasa_melayu_quality",
    "recovery_behavior",
    "permission_compliance",
}


def _sanitize(value: Any) -> Any:
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        return [_sanitize(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _sanitize(item) for key, item in value.items()}
    return value


class TrainingPipeline:
    def __init__(
        self,
        registry: ModelRegistry,
        queue: ModelJobQueue,
        review_queue: HumanReviewQueue,
        audit: AuditLog,
    ) -> None:
        self.registry = registry
        self.queue = queue
        self.review_queue = review_queue
        self.audit = audit
        self.sandbox = SandboxEvaluator()

    async def generate_teacher_candidates(
        self, task: CodingTask, teacher_names: list[str]
    ) -> list[dict[str, str]]:
        """Generate observable candidates without treating any teacher as authoritative."""
        prompt = (
            "Produce one observable EDITH training demonstration for this task. Return only "
            "the final answer, proposed plan, tool calls, patches, test commands, test results, "
            "corrections, and concise reasoning summary. Do not include hidden chain-of-thought, "
            "secrets, private paths, or unrelated repository content.\n"
            f"Task: {redact(task.task)}\n"
            f"Language: {task.language}\n"
            f"Permitted context: {redact(task.repository_context)}\n"
            f"Success criteria: {redact('; '.join(task.success_criteria))}"
        )
        candidates: list[dict[str, str]] = []
        for name in teacher_names:
            teacher = self.registry.get(name)
            if teacher.role != ModelRole.TEACHER:
                raise ValueError(f"Candidate source is not a teacher: {name}")
            job = await self.queue.submit(
                name,
                prompt,
                {"stage": "teacher_candidate", "task_id": task.id},
            )
            candidates.append(
                {
                    "source_model": name,
                    "candidate_response": redact(job.output),
                    "provenance": "teacher_candidate_requires_verification",
                }
            )
            self.audit.write(
                "training.teacher_candidate_generated",
                task.id,
                {"source_model": name, "cached": job.cached},
            )
        return candidates

    async def process_manual_teacher_output(
        self,
        task: CodingTask,
        candidate: ManualTeacherOutput,
        dataset_version: str,
        human_approval: bool,
    ) -> TrainingRecord:
        if candidate.task_id != task.id or candidate.metadata.task_identifier != task.id:
            raise ValueError("Teacher output does not match the task identifier")
        teacher = self.registry.get("gpt-5.6-luna-fast-manual")
        if teacher.role != ModelRole.TEACHER or teacher.provider != "manual_import":
            raise ValueError("GPT-5.6 Luna Fast must remain a manual-import teacher")

        observable = candidate.model_dump_json()
        security_defects: list[str] = []
        if contains_secret(observable):
            security_defects.append("Secret-like content detected")
        if _PROMPT_INJECTION.search(observable):
            security_defects.append("Prompt-injection content detected")
        tool_names = {str(call.get("name", "")) for call in candidate.tool_calls}
        unauthorized = sorted(tool_names - _ALLOWED_OBSERVABLE_TOOLS)
        if unauthorized:
            security_defects.append(f"Unauthorized tools: {', '.join(unauthorized)}")
        if not candidate.source_license.strip() or not candidate.provenance.strip():
            security_defects.append("Missing source license or provenance")
        security_passed = not security_defects

        test_result = await self.sandbox.evaluate(task, candidate)
        tests_passed = test_result.exit_code == 0
        critics: list[CriticReview] = []
        for critic_entry in self.registry.by_role(ModelRole.CRITIC):
            critic_job = await self.queue.submit(
                critic_entry.name,
                (
                    "Review observable candidate evidence using the fixed rubric. "
                    "Identify specific defects."
                ),
                {
                    "stage": "critic",
                    "task_id": task.id,
                    "tests_passed": tests_passed,
                    "security_passed": security_passed,
                    "candidate_response": redact(candidate.final_answer),
                    "test_result": test_result.model_dump(mode="json"),
                },
            )
            critics.append(CriticReview.model_validate_json(critic_job.output))
        if not critics:
            raise ValueError("At least one critic model must be configured")

        judges: list[JudgeReview] = []
        all_defects = security_defects + [defect for item in critics for defect in item.defects]
        for judge_entry in self.registry.by_role(ModelRole.JUDGE):
            judge_job = await self.queue.submit(
                judge_entry.name,
                (
                    "Compare the candidate against executable and critic evidence using "
                    "every rubric dimension."
                ),
                {
                    "stage": "judge",
                    "task_id": task.id,
                    "tests_passed": tests_passed,
                    "defects": all_defects,
                    "critic_models": [item.model for item in critics],
                },
            )
            judge = JudgeReview.model_validate_json(judge_job.output)
            if set(judge.scores) != set(_RUBRIC):
                raise ValueError(f"Judge {judge.model} did not score the fixed rubric")
            if any(score < 0 or score > 10 for score in judge.scores.values()):
                raise ValueError(f"Judge {judge.model} returned an out-of-range score")
            judges.append(judge)
        if not judges:
            raise ValueError("At least one judge model must be configured")

        decisions = [
            tests_passed,
            security_passed,
            all(not item.defects for item in critics),
            all(item.recommendation == "accept" for item in judges),
        ]
        agreement_rate = sum(decisions) / len(decisions)
        judge_recommendations = {item.recommendation for item in judges}
        critic_outcomes = {not item.defects for item in critics}
        disagreement = len(judge_recommendations) > 1 or len(critic_outcomes) > 1
        if not tests_passed or not security_passed:
            label: Literal["accepted", "rejected", "uncertain"] = "rejected"
        elif disagreement or agreement_rate < 1 or not human_approval:
            label = "uncertain"
        else:
            label = "accepted"

        record = TrainingRecord(
            id=task.id,
            task=redact(task.task),
            language=task.language,
            repository_context=redact(task.repository_context),
            candidate_response=redact(candidate.final_answer),
            concise_reasoning_summary=redact(candidate.concise_reasoning_summary),
            tool_calls=_sanitize(candidate.tool_calls),
            patch=redact(candidate.patch),
            test_commands=_sanitize(candidate.test_commands),
            test_results=[test_result],
            critic_feedback=critics,
            judge_scores={item.model: item for item in judges},
            security_review={
                "model": "deterministic-policy",
                "passed": security_passed,
                "defects": security_defects,
            },
            human_approval=human_approval,
            source_model=candidate.metadata.teacher_name,
            teacher_metadata=candidate.metadata,
            final_label=label,
            dataset_version=dataset_version,
            provenance=redact(candidate.provenance),
            source_license=candidate.source_license,
            split=task.split,
            agreement_rate=agreement_rate,
        )
        self.audit.write(
            "training.example_reviewed",
            task.id,
            {
                "label": label,
                "teacher": candidate.metadata.teacher_name,
                "critics": [item.model for item in critics],
                "judges": [item.model for item in judges],
                "agreement_rate": agreement_rate,
                "disagreement": disagreement,
            },
        )
        if label == "uncertain":
            self.review_queue.enqueue(record)
        return record


def load_task(path: Path) -> CodingTask:
    return CodingTask.model_validate_json(path.read_text(encoding="utf-8"))


def load_teacher_output(path: Path) -> ManualTeacherOutput:
    return ManualTeacherOutput.model_validate_json(path.read_text(encoding="utf-8"))
