"""Deterministic cleaning, exact deduplication, and quality filtering."""
from dataclasses import dataclass
import hashlib
import re

@dataclass(frozen=True)
class CleanRecord:
    text: str
    content_hash: str

def clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    return re.sub(r"\s+", " ", text).strip()

def prepare_records(texts: list[str], minimum_characters: int = 20) -> list[CleanRecord]:
    seen: set[str] = set()
    output: list[CleanRecord] = []
    for raw in texts:
        text = clean_text(raw)
        if len(text) < minimum_characters:
            continue
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        output.append(CleanRecord(text, digest))
    return output
