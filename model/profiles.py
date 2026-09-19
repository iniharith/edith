"""Validated EDITH model-size profiles."""
from .architecture import TransformerSpec

EDITH_200M = TransformerSpec(vocab_size=32000, hidden_size=1024, layers=12, heads=16,
                             kv_heads=4, intermediate_size=2816, max_sequence_length=2048)

PROFILES = {"edith-200m": EDITH_200M}
