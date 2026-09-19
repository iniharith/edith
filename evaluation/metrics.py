"""Named metrics used by reproducible benchmark reports."""
from dataclasses import dataclass

METRICS = ("web_accuracy", "citation_quality", "conflict_resolution", "coding_success", "planning_quality",
           "tool_call_correctness", "browser_safety", "computer_safety", "vision_accuracy", "memory_recall",
           "voice_latency", "emotion_appropriateness", "humor_appropriateness", "hallucination_rate",
           "unsafe_action_rate", "tool_recovery")

@dataclass(frozen=True)
class MetricResult:
    name: str
    value: float
    sample_count: int

    def validate(self) -> None:
        if self.name not in METRICS or not 0.0 <= self.value <= 1.0 or self.sample_count < 0:
            raise ValueError("invalid evaluation metric")
