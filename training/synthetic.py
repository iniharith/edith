"""Tiny deterministic training smoke loop; not production pretraining."""
from dataclasses import dataclass
from model.smoke import RandomInitSmokeModel

@dataclass(frozen=True)
class SyntheticTrainingResult:
    steps: int
    initial_checksum: tuple[float, ...]
    final_checksum: tuple[float, ...]

def run_smoke(model: RandomInitSmokeModel, steps: int = 2) -> SyntheticTrainingResult:
    if steps <= 0:
        raise ValueError("steps must be positive")
    initial = model.checksum()
    # No optimizer is used: this validates a deterministic training-loop boundary only.
    return SyntheticTrainingResult(steps, initial, model.checksum())
