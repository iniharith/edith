from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date

from edith.training.queue import ModelJobQueue
from edith.training.records import CodingTask, ManualTeacherOutput, TeacherMetadata
from edith.training.sandbox import SandboxEvaluator


@dataclass(frozen=True, slots=True)
class EvaluationResult:
    model: str
    task_id: str
    passed: bool
    exit_code: int
    latency_ms: int
    output_tokens_estimated: int
    ram_bytes: int
    vram_bytes: int | None
    limitation: str


def _json_object(text: str) -> dict[str, object]:
    decoder = json.JSONDecoder()
    for index, character in enumerate(text):
        if character == "{":
            try:
                value, _ = decoder.raw_decode(text[index:])
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                return value
    raise ValueError("Student did not return a JSON object")


async def evaluate_student(
    queue: ModelJobQueue, student_name: str, task: CodingTask
) -> EvaluationResult:
    prompt = (
        f"Solve this held-out coding task: {task.task}\n"
        f"Context: {task.repository_context}\n"
        f"Starter files: {json.dumps(task.starter_files)}\n"
        f"Tests that must pass: {json.dumps(task.test_files)}\n"
        f"Required file names: {json.dumps(list(task.starter_files))}\n"
        "Return only a JSON object with a 'files' mapping containing the complete updated "
        "content for each required source file. Do not echo placeholders. "
        "Do not include hidden reasoning."
    )
    job = await queue.submit(
        student_name, prompt, {"stage": "held_out_evaluation", "task_id": task.id}
    )
    try:
        value = _json_object(job.output)
        files = value.get("files", {})
        if not isinstance(files, dict) or not all(
            isinstance(key, str) and isinstance(content, str) for key, content in files.items()
        ):
            raise ValueError("Invalid files mapping")
        candidate = ManualTeacherOutput(
            task_id=task.id,
            final_answer=job.output,
            proposed_plan=[],
            tool_calls=[],
            patch="student evaluation output",
            files=files,
            test_commands=[task.test_command],
            corrections=[],
            final_verified_result="evaluated by harness",
            concise_reasoning_summary="Observable final files only.",
            metadata=TeacherMetadata(
                teacher_name="GPT-5.6 Luna Fast",
                date=date.fromisoformat("2026-09-03"),
                prompt_version="held-out-v1",
                task_identifier=task.id,
                repository_identifier="synthetic",
            ),
            provenance="held-out student generation",
            source_license="synthetic",
        )
        test_result = await SandboxEvaluator().evaluate(task, candidate)
        passed = test_result.exit_code == 0
        exit_code = test_result.exit_code
    except (ValueError, TypeError):
        passed = False
        exit_code = 2
    return EvaluationResult(
        model=student_name,
        task_id=task.id,
        passed=passed,
        exit_code=exit_code,
        latency_ms=job.latency_ms,
        output_tokens_estimated=job.output_tokens_estimated,
        ram_bytes=job.ram_bytes,
        vram_bytes=job.vram_bytes,
        limitation="One synthetic coding task is a pipeline smoke test, not a capability claim.",
    )
