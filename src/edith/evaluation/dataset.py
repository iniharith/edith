from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class BilingualExample(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1]
    id: str
    split: Literal["train", "validation", "test"]
    input_language: Literal["en", "ms", "mixed"]
    expected_response_language: Literal["en", "ms"]
    locale: Literal["en-MY", "ms-MY"]
    capability_tags: set[str] = Field(min_length=1)
    prompt: str = Field(min_length=1)
    reference_response: str = Field(min_length=1)
    must_preserve: list[str] = Field(default_factory=list)
    provenance: str
    source_license: str
    human_reviewed: bool


def load_bilingual_examples(path: Path) -> list[BilingualExample]:
    examples = [
        BilingualExample.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    identifiers = [example.id for example in examples]
    if len(identifiers) != len(set(identifiers)):
        raise ValueError("Bilingual example IDs must be unique")
    if {example.split for example in examples} != {"train", "validation", "test"}:
        raise ValueError("Bilingual examples require non-empty train, validation, and test splits")
    for example in examples:
        if any(
            identifier not in example.reference_response for identifier in example.must_preserve
        ):
            raise ValueError(f"Bilingual example does not preserve identifiers: {example.id}")
    return examples
