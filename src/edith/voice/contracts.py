from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class VoiceState(StrEnum):
    DISABLED = "disabled"
    PERMISSION_REQUIRED = "permission_required"
    IDLE = "idle"
    LISTENING = "listening"
    SPEECH_DETECTED = "speech_detected"
    TRANSCRIBING = "transcribing"
    THINKING = "thinking"
    SPEAKING = "speaking"
    INTERRUPTED = "interrupted"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class CapturedAudio:
    pcm_s16le: bytes
    sample_rate: int
    duration_ms: int
    speech_detected: bool


@dataclass(frozen=True, slots=True)
class Transcript:
    text: str
    language: str
    confidence: float
    duration_ms: int


@dataclass(frozen=True, slots=True)
class VoiceTurn:
    transcript: Transcript | None
    response: str
    task_id: str | None
    state: VoiceState
    retained: bool


class AudioCapture(Protocol):
    def capture(self, stop_requested: StopSignal) -> CapturedAudio: ...


class SpeechRecognizer(Protocol):
    def transcribe(self, audio: CapturedAudio) -> Transcript: ...

    def unload(self) -> None: ...


class SpeechSynthesizer(Protocol):
    async def speak(self, text: str) -> None: ...

    def stop(self) -> None: ...


class StopSignal(Protocol):
    def is_set(self) -> bool: ...
