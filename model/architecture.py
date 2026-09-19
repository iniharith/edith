"""Original EDITH decoder-only Transformer implementation (optional PyTorch runtime)."""
from dataclasses import dataclass
import math

try:
    import torch
    from torch import nn
    import torch.nn.functional as F
except ImportError:  # dependency gate is explicit
    torch = None
    nn = None
    F = None

@dataclass(frozen=True)
class TransformerSpec:
    vocab_size: int = 32000
    hidden_size: int = 2048
    layers: int = 24
    heads: int = 16
    kv_heads: int = 8
    intermediate_size: int = 5504
    max_sequence_length: int = 4096

    def validate(self) -> None:
        if min(self.vocab_size, self.hidden_size, self.layers, self.heads, self.kv_heads, self.intermediate_size) <= 0:
            raise ValueError("all model dimensions must be positive")
        if self.hidden_size % self.heads or self.heads % self.kv_heads:
            raise ValueError("hidden/head dimensions are incompatible")

    def estimated_parameters(self) -> int:
        head_dim = self.hidden_size // self.heads
        attention = self.hidden_size * self.hidden_size * 2 + 2 * self.hidden_size * self.kv_heads * head_dim
        feed_forward = 3 * self.hidden_size * self.intermediate_size
        return self.vocab_size * self.hidden_size * 2 + self.layers * (attention + feed_forward + 2 * self.hidden_size)

if nn is not None:
    class RMSNorm(nn.Module):
        def __init__(self, size: int, eps: float = 1e-6):
            super().__init__(); self.weight = nn.Parameter(torch.ones(size)); self.eps = eps
        def forward(self, x):
            return x * torch.rsqrt(x.pow(2).mean(-1, keepdim=True) + self.eps) * self.weight

    def rotary(x):
        _, sequence, _, dimension = x.shape
        half = dimension // 2
        frequencies = torch.arange(half, device=x.device, dtype=torch.float32) / half
        frequencies = 1.0 / (10000 ** frequencies)
        angles = torch.arange(sequence, device=x.device)[:, None] * frequencies[None, :]
        cos, sin = angles.cos()[None, :, None, :], angles.sin()[None, :, None, :]
        left, right = x[..., :half], x[..., half:]
        return torch.cat((left * cos - right * sin, right * cos + left * sin), dim=-1).to(x.dtype)

    class Block(nn.Module):
        def __init__(self, spec: TransformerSpec):
            super().__init__(); self.spec = spec; h = spec.hidden_size; d = h // spec.heads
            self.q = nn.Linear(h, h, bias=False); self.k = nn.Linear(h, spec.kv_heads * d, bias=False)
            self.v = nn.Linear(h, spec.kv_heads * d, bias=False); self.o = nn.Linear(h, h, bias=False)
            self.up = nn.Linear(h, spec.intermediate_size * 2, bias=False); self.down = nn.Linear(spec.intermediate_size, h, bias=False)
            self.attn_norm = RMSNorm(h); self.ffn_norm = RMSNorm(h)
        def forward(self, x):
            batch, sequence, _ = x.shape; d = self.spec.hidden_size // self.spec.heads
            base = self.attn_norm(x)
            q = rotary(self.q(base).view(batch, sequence, self.spec.heads, d))
            k = rotary(self.k(base).view(batch, sequence, self.spec.kv_heads, d))
            v = self.v(base).view(batch, sequence, self.spec.kv_heads, d)
            repeat = self.spec.heads // self.spec.kv_heads
            k, v = k.repeat_interleave(repeat, 2), v.repeat_interleave(repeat, 2)
            attention = F.scaled_dot_product_attention(q.transpose(1, 2), k.transpose(1, 2), v.transpose(1, 2), is_causal=True)
            x = x + self.o(attention.transpose(1, 2).reshape(batch, sequence, -1))
            gate, value = self.up(self.ffn_norm(x)).chunk(2, dim=-1)
            return x + self.down(F.silu(gate) * value)

    class EdithTransformer(nn.Module):
        def __init__(self, spec: TransformerSpec):
            super().__init__(); spec.validate(); self.spec = spec
            self.embedding = nn.Embedding(spec.vocab_size, spec.hidden_size)
            self.blocks = nn.ModuleList(Block(spec) for _ in range(spec.layers))
            self.norm = RMSNorm(spec.hidden_size); self.output = nn.Linear(spec.hidden_size, spec.vocab_size, bias=False)
            self.apply(self._initialize)
        @staticmethod
        def _initialize(module):
            if isinstance(module, (nn.Linear, nn.Embedding)): nn.init.normal_(module.weight, mean=0.0, std=0.02)
        def forward(self, token_ids):
            x = self.embedding(token_ids)
            for block in self.blocks: x = block(x)
            return self.output(self.norm(x))

def build_model(spec: TransformerSpec):
    spec.validate()
    if torch is None:
        raise RuntimeError("PyTorch is required to instantiate the EDITH model")
    return EdithTransformer(spec)
