"""Machine-readable records for the Matrix memory and audit surfaces."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

@dataclass(frozen=True)
class Fact:
    claim: str
    source: str
    confidence: float
    freshness: float
    contradictions: tuple[str, ...] = ()
    reviewed: bool = False

@dataclass(frozen=True)
class Episode:
    task_id: str
    actions: tuple[str, ...]
    outcome: str
    lessons: tuple[str, ...] = ()
    confidence: float = 0.0

@dataclass(frozen=True)
class Skill:
    name: str
    steps: tuple[str, ...]
    prerequisites: tuple[str, ...] = ()
    reviewed: bool = False

@dataclass(frozen=True)
class UserPreference:
    key: str
    value: Any
    source: str = "user"
    reviewed: bool = False

@dataclass(frozen=True)
class ToolCallRecord:
    tool: str
    arguments: dict[str, Any]
    success: bool
    permission: str
    error: str = ""
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

@dataclass(frozen=True)
class PermissionRecord:
    action: str
    level: str
    approved: bool
    reason: str = ""
    permission_id: str = field(default_factory=lambda: str(uuid4()))
