"""Reviewed orchestration plan; expensive training is deliberately not invoked."""
from dataclasses import dataclass
from .config import TrainingConfig
from .manifest import DatasetManifest

STAGES = ("validate_manifest", "clean_and_deduplicate", "train_tokenizer", "random_initialize_model",
          "pretrain", "instruction_tune", "tool_and_safety_tune", "evaluate", "quantize")

@dataclass(frozen=True)
class TrainingPlan:
    stages: tuple[str, ...]
    ready: bool
    blockers: tuple[str, ...]

def plan(config: TrainingConfig, manifest: DatasetManifest, hardware_approved: bool = False) -> TrainingPlan:
    config.validate()
    manifest.validate()
    blockers = [] if hardware_approved else ["hardware and budget approval required before training"]
    return TrainingPlan(STAGES, not blockers, tuple(blockers))
