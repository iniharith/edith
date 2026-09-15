from __future__ import annotations


class ByteTokenizer:
    """Deterministic standalone tokenizer with no external vocabulary or model."""

    bos_id = 256
    eos_id = 257
    pad_id = 258
    unk_id = 259
    vocab_size = 260

    def encode(self, text: str, *, add_special_tokens: bool = True) -> list[int]:
        tokens = list(text.encode("utf-8", errors="replace"))
        if add_special_tokens:
            return [self.bos_id, *tokens, self.eos_id]
        return tokens

    def decode(self, tokens: list[int]) -> str:
        return bytes(token for token in tokens if 0 <= token < 256).decode(
            "utf-8", errors="replace"
        )
