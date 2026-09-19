from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4

@dataclass
class ExperimentRecord:
    hypothesis: str
    plan: list[str]
    permission: str = "sandbox"
    observations: list[str] = field(default_factory=list)
    measurements: dict = field(default_factory=dict)
    conclusion: str = ""
    reviewed: bool = False
    experiment_id: str = field(default_factory=lambda: str(uuid4()))
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
