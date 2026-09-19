"""Tiny random-init model smoke contract; not the production EDITH model."""
from dataclasses import dataclass
import random
from .config import ModelConfig

@dataclass
class RandomInitSmokeModel:
    config: ModelConfig
    seed: int
    weights: list[float]

    @classmethod
    def create(cls, config: ModelConfig, seed: int = 42) -> "RandomInitSmokeModel":
        config.validate()
        rng = random.Random(seed)
        # Deliberately tiny: validates initialization/reproducibility without allocating a large model.
        return cls(config, seed, [rng.uniform(-0.02, 0.02) for _ in range(16)])

    def checksum(self) -> tuple[float, ...]:
        return tuple(self.weights)
