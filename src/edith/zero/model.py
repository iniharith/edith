from __future__ import annotations

from typing import Any

from edith.zero.config import ZeroConfig


def create_model(config: ZeroConfig) -> Any:
    """Create EDITH Zero without loading Gemma, Qwen, or any other base model."""
    try:
        import torch
        from torch import nn
    except ImportError as exc:
        raise RuntimeError("EDITH Zero requires the optional PyTorch training stack") from exc

    class CausalZeroModel(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.token_embedding = nn.Embedding(config.vocab_size, config.hidden_size)
            self.position_embedding = nn.Embedding(config.context_length, config.hidden_size)
            layer = nn.TransformerEncoderLayer(
                d_model=config.hidden_size,
                nhead=config.attention_heads,
                dim_feedforward=config.intermediate_size,
                dropout=config.dropout,
                batch_first=True,
                norm_first=True,
                activation="gelu",
            )
            self.blocks = nn.TransformerEncoder(layer, num_layers=config.layers)
            self.norm = nn.LayerNorm(config.hidden_size)
            self.lm_head = nn.Linear(config.hidden_size, config.vocab_size, bias=False)
            self.lm_head.weight = self.token_embedding.weight

        def forward(self, input_ids: Any) -> Any:
            positions = torch.arange(input_ids.shape[1], device=input_ids.device)
            hidden = self.token_embedding(input_ids) + self.position_embedding(positions)
            mask = torch.full(
                (input_ids.shape[1], input_ids.shape[1]),
                float("-inf"),
                device=input_ids.device,
            ).triu(1)
            return self.lm_head(self.norm(self.blocks(hidden, mask=mask)))

    return CausalZeroModel()
