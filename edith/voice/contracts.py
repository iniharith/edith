from dataclasses import dataclass
from typing import Protocol

@dataclass(frozen=True)
class VoiceMetrics:
    transcription_latency_ms: float | None = None
    synthesis_latency_ms: float | None = None

class LocalVoiceProvider(Protocol):
    def transcribe_stream(self, audio: bytes) -> str: ...
    def synthesize_stream(self, text: str, controls: dict) -> bytes: ...
