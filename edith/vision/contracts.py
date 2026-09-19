"""Future local vision/OCR adapter boundary."""
from dataclasses import dataclass
from typing import Protocol

@dataclass(frozen=True)
class VisionResult:
    text: str = ""
    elements: tuple[dict, ...] = ()
    confidence: float = 0.0

class LocalVisionProvider(Protocol):
    def analyze_image(self, image: bytes) -> VisionResult: ...
