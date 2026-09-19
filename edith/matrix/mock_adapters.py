"""Deterministic adapters for tests; no device, browser, or network access."""
from .adapters import ScreenFrame, UiAction

class MockComputer:
    def __init__(self) -> None:
        self.actions: list[UiAction] = []
    def observe(self) -> ScreenFrame:
        return ScreenFrame(b"mock-screen", 800, 600, "test")
    def propose(self, action: UiAction) -> UiAction:
        self.actions.append(action)
        return action

class MockVision:
    def analyze(self, frame: ScreenFrame) -> dict:
        return {"width": frame.width, "height": frame.height, "elements": []}

class MockVoice:
    def receive_audio(self, chunk: bytes) -> str | None:
        return "[mock transcription]" if chunk else None
    def speak(self, text: str, controls: dict) -> bytes:
        return text.encode("utf-8")
