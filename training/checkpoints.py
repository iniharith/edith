"""Checkpoint metadata contract for reproducible local model artifacts."""
from dataclasses import dataclass

@dataclass(frozen=True)
class CheckpointMetadata:
    step: int
    config_hash: str
    dataset_manifest_hash: str
    tokenizer_hash: str
    weights_origin: str = "random_initialization"

    def validate(self) -> None:
        if self.weights_origin != "random_initialization":
            raise ValueError("checkpoint weights must originate from random initialization")
        if self.step < 0 or not self.config_hash or not self.dataset_manifest_hash or not self.tokenizer_hash:
            raise ValueError("checkpoint metadata is incomplete")
