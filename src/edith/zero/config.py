from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ZeroConfig:
    """Laptop-sized starting configuration, not a production capability claim."""

    vocab_size: int = 260
    context_length: int = 1_024
    hidden_size: int = 384
    layers: int = 6
    attention_heads: int = 6
    intermediate_size: int = 1_024
    dropout: float = 0.0

    def __post_init__(self) -> None:
        if self.hidden_size % self.attention_heads:
            raise ValueError("hidden_size must be divisible by attention_heads")
        if (
            min(
                self.vocab_size,
                self.context_length,
                self.hidden_size,
                self.layers,
                self.attention_heads,
                self.intermediate_size,
            )
            < 1
        ):
            raise ValueError("EDITH Zero dimensions must be positive")
        if not 0 <= self.dropout < 1:
            raise ValueError("dropout must be between 0 and 1")
