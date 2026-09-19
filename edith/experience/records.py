from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

@dataclass
class ExperienceRecord:
    task_id: str
    actions: list[str]
    observations: list[str]
    outcome: str
    failures: list[str] = field(default_factory=list)
    lessons: list[str] = field(default_factory=list)
    reviewed: bool = False
    experience_id: str = field(default_factory=lambda: str(uuid4()))
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_memory_record(self):
        from edith.memory.records import MemoryRecord
        return MemoryRecord("episodic", {"task_id": self.task_id, "actions": self.actions, "observations": self.observations, "outcome": self.outcome, "failures": self.failures, "lessons": self.lessons}, reviewed=self.reviewed)

    def promote_to_skill(self, name: str) -> dict:
        if not self.reviewed or not self.lessons or self.failures:
            raise ValueError("only reviewed successful experiences can become skills")
        return {"kind": "skill", "content": {"name": name, "steps": self.actions, "lessons": self.lessons}, "reviewed": True}
