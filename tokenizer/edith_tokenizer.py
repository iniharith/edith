"""Small deterministic tokenizer prototype for contract testing.

This is not the production tokenizer trainer; it provides stable special-token
semantics and serialization until a trained vocabulary is selected.
"""
from dataclasses import dataclass
import json
from pathlib import Path
import re

@dataclass
class EdithTokenizer:
    vocabulary: dict[str, int]
    unk_token: str = "<unk>"
    bos_token: str = "<bos>"
    eos_token: str = "<eos>"

    @classmethod
    def default(cls) -> "EdithTokenizer":
        return cls({"<unk>": 0, "<bos>": 1, "<eos>": 2})

    def encode(self, text: str, add_special_tokens: bool = True) -> list[int]:
        tokens = re.findall(r"\w+|[^\w\s]", text, flags=re.UNICODE)
        result = [self.vocabulary.get(token, self.vocabulary[self.unk_token]) for token in tokens]
        if add_special_tokens:
            result = [self.vocabulary[self.bos_token], *result, self.vocabulary[self.eos_token]]
        return result

    def decode(self, ids: list[int]) -> str:
        inverse = {value: key for key, value in self.vocabulary.items()}
        return " ".join(inverse.get(token_id, self.unk_token) for token_id in ids)

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(self.vocabulary, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "EdithTokenizer":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))
