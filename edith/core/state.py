"""Shared task-state schema exchanged by Matrix cells."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import uuid4
import json

class TaskStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    WAITING = "waiting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

@dataclass(frozen=True)
class Observation:
    source: str
    content: Any
    confidence: float = 0.0
    provenance: dict[str, Any] = field(default_factory=dict)

@dataclass(frozen=True)
class ActionProposal:
    cell: str
    tool: str
    arguments: dict[str, Any]
    permission_level: str = "suggest"
    rationale: str = ""

@dataclass
class TaskState:
    user_input: str
    task_id: str = field(default_factory=lambda: str(uuid4()))
    status: TaskStatus = TaskStatus.CREATED
    goals: list[str] = field(default_factory=list)
    observations: list[Observation] = field(default_factory=list)
    proposals: list[ActionProposal] = field(default_factory=list)
    citations: list[dict[str, Any]] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def add_observation(self, observation: Observation) -> None:
        if not 0.0 <= observation.confidence <= 1.0:
            raise ValueError("observation confidence must be between 0 and 1")
        self.observations.append(observation)

    def to_dict(self) -> dict[str, Any]:
        return {"task_id": self.task_id, "user_input": self.user_input, "status": self.status.value,
                "goals": self.goals, "observations": [observation.__dict__ for observation in self.observations],
                "proposals": [proposal.__dict__ for proposal in self.proposals], "citations": self.citations,
                "errors": self.errors, "metadata": self.metadata, "created_at": self.created_at}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, sort_keys=True)
