from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class TeacherMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    teacher_name: Literal["GPT-5.6 Luna Fast"]
    date: date
    prompt_version: str
    task_identifier: str
    repository_identifier: str
    model_settings: dict[str, Any] = Field(default_factory=dict)


class ManualTeacherOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str
    final_answer: str
    proposed_plan: list[str]
    tool_calls: list[dict[str, Any]]
    patch: str
    files: dict[str, str]
    test_commands: list[list[str]]
    corrections: list[str]
    final_verified_result: str
    concise_reasoning_summary: str
    metadata: TeacherMetadata
    provenance: str
    source_license: str


class CodingTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    task: str
    language: str
    repository_context: str
    starter_files: dict[str, str]
    test_files: dict[str, str]
    test_command: list[str]
    success_criteria: list[str]
    split: Literal["train", "validation", "test"]


class TestResult(BaseModel):
    command: list[str]
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    sandbox: str


class CriticReview(BaseModel):
    model: str
    defects: list[str]
    correctness: float = Field(ge=0, le=1)
    security: Literal["pass", "fail"]
    instruction_following: Literal["pass", "fail"]


class JudgeReview(BaseModel):
    model: str
    scores: dict[str, int]
    reasons: list[str]
    recommendation: Literal["accept", "reject", "uncertain"]


class TrainingRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    task: str
    language: str
    repository_context: str
    candidate_response: str
    concise_reasoning_summary: str
    tool_calls: list[dict[str, Any]]
    patch: str
    test_commands: list[list[str]]
    test_results: list[TestResult]
    critic_feedback: list[CriticReview]
    judge_scores: dict[str, JudgeReview]
    security_review: dict[str, Any]
    human_approval: bool
    source_model: str
    teacher_metadata: TeacherMetadata
    final_label: Literal["accepted", "rejected", "uncertain"]
    dataset_version: str
    provenance: str
    source_license: str
    split: Literal["train", "validation", "test"]
    agreement_rate: float = Field(ge=0, le=1)
