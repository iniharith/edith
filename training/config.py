"""Reproducible, random-initialization training configuration."""
from dataclasses import dataclass

@dataclass(frozen=True)
class TrainingConfig:
    seed: int = 42
    parameter_target: str = "0.6B-1.7B"
    maximum_parameters: int = 4_000_000_000
    sequence_length: int = 4096
    tokenizer_name: str = "edith-custom"
    initialization: str = "random"
    checkpoint_interval_steps: int = 1000

    def validate(self) -> None:
        if self.initialization != "random":
            raise ValueError("EDITH must initialize model weights randomly")
        if self.maximum_parameters > 4_000_000_000:
            raise ValueError("model exceeds EDITH's 4B parameter ceiling")
        if self.seed < 0 or self.sequence_length <= 0:
            raise ValueError("seed and sequence length must be valid")
