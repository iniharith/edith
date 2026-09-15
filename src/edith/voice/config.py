from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class VoiceConfig:
    enabled: bool = False
    microphone_allowed: bool = False
    input_device: int | None = None
    sample_rate: int = 16_000
    frame_ms: int = 30
    vad_rms_threshold: int = 450
    silence_ms: int = 900
    max_seconds: int = 30
    wake_phrase_enabled: bool = False
    wake_phrase: str = "edith"
    stt_model_path: Path = Path("models/voice/faster-whisper-base")
    transcript_retention: str = "none"
    tts_voice: str = ""
    tts_rate: int = 0

    def __post_init__(self) -> None:
        if self.sample_rate != 16_000:
            raise ValueError("Local speech recognition requires a 16000 Hz sample rate")
        if self.frame_ms not in {10, 20, 30}:
            raise ValueError("Voice frame size must be 10, 20, or 30 ms")
        if not 1 <= self.max_seconds <= 120:
            raise ValueError("Voice capture must be between 1 and 120 seconds")
        if self.transcript_retention not in {"none", "local"}:
            raise ValueError("Transcript retention must be none or local")
        if not -10 <= self.tts_rate <= 10:
            raise ValueError("SAPI speech rate must be between -10 and 10")
        if self.wake_phrase_enabled and not self.microphone_allowed:
            raise ValueError("Wake phrase mode requires explicit microphone permission")

    @classmethod
    def from_env(cls, root: Path) -> VoiceConfig:
        device = os.getenv("EDITH_VOICE_DEVICE", "").strip()
        return cls(
            enabled=os.getenv("EDITH_VOICE_ENABLED", "false").lower() == "true",
            microphone_allowed=os.getenv("EDITH_MICROPHONE_ALLOWED", "false").lower() == "true",
            input_device=int(device) if device else None,
            sample_rate=int(os.getenv("EDITH_VOICE_SAMPLE_RATE", "16000")),
            vad_rms_threshold=int(os.getenv("EDITH_VAD_THRESHOLD", "450")),
            silence_ms=int(os.getenv("EDITH_VAD_SILENCE_MS", "900")),
            max_seconds=int(os.getenv("EDITH_VOICE_MAX_SECONDS", "30")),
            wake_phrase_enabled=os.getenv("EDITH_WAKE_PHRASE_ENABLED", "false").lower() == "true",
            wake_phrase=os.getenv("EDITH_WAKE_PHRASE", "edith").strip().lower(),
            stt_model_path=Path(
                os.getenv(
                    "EDITH_STT_MODEL_PATH",
                    root / "models" / "voice" / "faster-whisper-base",
                )
            ).resolve(),
            transcript_retention=os.getenv("EDITH_TRANSCRIPT_RETENTION", "none").lower(),
            tts_voice=os.getenv("EDITH_TTS_VOICE", ""),
            tts_rate=int(os.getenv("EDITH_TTS_RATE", "0")),
        )
