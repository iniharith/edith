from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TaskStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    WAITING_INPUT = "waiting_input"
    VERIFYING = "verifying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    BUDGET_EXHAUSTED = "budget_exhausted"


class TaskContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str = Field(default_factory=lambda: str(uuid4()))
    goal: str = Field(min_length=1, max_length=50_000)
    approved_roots: list[Path] = Field(min_length=1)
    allowed_tools: set[str] = Field(default_factory=set)
    network_allowed: bool = False
    computer_control_allowed: bool = False
    destructive_actions_allowed: bool = False
    max_iterations: int = Field(default=8, ge=1, le=16)
    time_budget_seconds: int = Field(default=0, ge=0, le=86_400)
    token_budget: int = Field(default=0, ge=0, le=1_000_000)
    success_criteria: list[str] = Field(default_factory=list, max_length=30)
    require_workspace_change: bool = False
    require_successful_command: bool = False
    require_file_verification: bool = False
    requires_confirmation: set[str] = Field(default_factory=set)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("approved_roots")
    @classmethod
    def normalize_roots(cls, roots: list[Path]) -> list[Path]:
        normalized = [root.expanduser().resolve(strict=True) for root in roots]
        if any(not root.is_dir() for root in normalized):
            raise ValueError("Every approved root must be a directory")
        return normalized


class TaskState(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contract: TaskContract
    status: TaskStatus = TaskStatus.CREATED
    iteration: int = 0
    plan: list[str] = Field(default_factory=list)
    completed_steps: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    verification: list[str] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class StructuredToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tool: str
    arguments: dict[str, Any]
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    changed_files: list[str] = Field(default_factory=list)
    diagnostics: list[str] = Field(default_factory=list)
    security_classification: str
    verification_status: str


class PendingApproval(BaseModel):
    model_config = ConfigDict(extra="forbid")

    call_id: str = Field(default_factory=lambda: str(uuid4()))
    tool: str
    arguments: dict[str, Any]
    reason: str
    status: Literal["pending"] = "pending"
