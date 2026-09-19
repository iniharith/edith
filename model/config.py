from dataclasses import dataclass

@dataclass(frozen=True)
class ModelConfig:
    architecture: str = "decoder_only_transformer"
    parameter_count: int = 600_000_000
    vocabulary_size: int = 32_000
    hidden_size: int = 2048
    layers: int = 24
    attention_heads: int = 16
    initialization: str = "random"
    quantization: str = "none"

    def validate(self) -> None:
        if self.architecture != "decoder_only_transformer":
            raise ValueError("EDITH currently targets a decoder-only transformer")
        if not 600_000_000 <= self.parameter_count <= 4_000_000_000:
            raise ValueError("parameter count must be between 0.6B and 4B")
        if self.initialization != "random":
            raise ValueError("model weights must be initialized randomly")
        if min(self.vocabulary_size, self.hidden_size, self.layers, self.attention_heads) <= 0:
            raise ValueError("model dimensions must be positive")
