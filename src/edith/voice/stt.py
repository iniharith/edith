from __future__ import annotations

import gc
import importlib
import math
from typing import Any

from edith.voice.config import VoiceConfig
from edith.voice.contracts import CapturedAudio, Transcript


class SpeechRecognitionError(RuntimeError):
    pass


class FasterWhisperRecognizer:
    def __init__(self, config: VoiceConfig) -> None:
        self.config = config
        self._model: Any = None

    def _load(self) -> Any:
        if self._model is not None:
            return self._model
        if not self.config.stt_model_path.is_dir():
            raise SpeechRecognitionError(
                f"Configured local STT model is missing: {self.config.stt_model_path}"
            )
        try:
            faster_whisper = importlib.import_module("faster_whisper")
        except ImportError as exc:
            raise SpeechRecognitionError("Install EDITH with the voice dependency group") from exc
        self._model = faster_whisper.WhisperModel(
            str(self.config.stt_model_path),
            device="cpu",
            compute_type="int8",
            local_files_only=True,
        )
        return self._model

    def transcribe(self, audio: CapturedAudio) -> Transcript:
        if not audio.speech_detected or not audio.pcm_s16le:
            raise SpeechRecognitionError("No speech was detected")
        if audio.sample_rate != 16_000:
            raise SpeechRecognitionError("STT currently requires 16 kHz microphone audio")
        try:
            numpy = importlib.import_module("numpy")
            samples = numpy.frombuffer(audio.pcm_s16le, dtype=numpy.int16).astype(numpy.float32)
            samples /= 32768.0
            segments, info = self._load().transcribe(
                samples,
                beam_size=3,
                vad_filter=False,
                condition_on_previous_text=False,
            )
            collected = list(segments)
        except SpeechRecognitionError:
            raise
        except Exception as exc:
            raise SpeechRecognitionError(f"Local transcription failed: {exc}") from exc
        text = " ".join(str(segment.text).strip() for segment in collected).strip()
        if not text:
            raise SpeechRecognitionError("Local transcription produced no text")
        probabilities = [math.exp(float(segment.avg_logprob)) for segment in collected]
        segment_confidence = sum(probabilities) / len(probabilities) if probabilities else 0.0
        language_confidence = float(getattr(info, "language_probability", 0.0))
        confidence = max(0.0, min(1.0, (segment_confidence + language_confidence) / 2))
        return Transcript(
            text=text,
            language=str(getattr(info, "language", "unknown")),
            confidence=confidence,
            duration_ms=audio.duration_ms,
        )

    def unload(self) -> None:
        self._model = None
        gc.collect()
