"""Provider-neutral interfaces for browser, computer, vision, and voice."""
from dataclasses import dataclass
from typing import Protocol, Sequence

@dataclass(frozen=True)
class ScreenFrame:
    image: bytes
    width: int
    height: int
    captured_at: str = ""

@dataclass(frozen=True)
class UiAction:
    action: str
    parameters: dict
    requires_confirmation: bool = True

class BrowserAdapter(Protocol):
    def open(self, url: str) -> None: ...
    def screenshot(self) -> ScreenFrame: ...
    def propose(self, action: UiAction) -> UiAction: ...

class ComputerAdapter(Protocol):
    def observe(self) -> ScreenFrame: ...
    def propose(self, action: UiAction) -> UiAction: ...

class VisionAdapter(Protocol):
    def analyze(self, frame: ScreenFrame) -> dict: ...

class SpeechToText(Protocol):
    def transcribe(self, audio: bytes) -> str: ...

class TextToSpeech(Protocol):
    def synthesize(self, text: str, controls: dict) -> bytes: ...

class VoiceSession(Protocol):
    def receive_audio(self, chunk: bytes) -> str | None: ...
    def speak(self, text: str, controls: dict) -> bytes: ...
