from __future__ import annotations

import importlib
import queue
import time
from contextlib import suppress
from typing import Any

from edith.voice.config import VoiceConfig
from edith.voice.contracts import CapturedAudio, StopSignal
from edith.voice.vad import VoiceActivityDetector


class VoiceCaptureError(RuntimeError):
    pass


class MicrophoneCapture:
    def __init__(self, config: VoiceConfig) -> None:
        self.config = config

    @staticmethod
    def devices() -> list[dict[str, Any]]:
        try:
            sounddevice = importlib.import_module("sounddevice")
        except ImportError as exc:
            raise VoiceCaptureError("Install EDITH with the voice dependency group") from exc
        return [dict(device) for device in sounddevice.query_devices()]

    def capture(self, stop_requested: StopSignal) -> CapturedAudio:
        if not self.config.enabled or not self.config.microphone_allowed:
            raise PermissionError("Explicit EDITH microphone permission is required")
        try:
            sounddevice = importlib.import_module("sounddevice")
        except ImportError as exc:
            raise VoiceCaptureError("Install EDITH with the voice dependency group") from exc
        frame_samples = self.config.sample_rate * self.config.frame_ms // 1_000
        silence_frames = self.config.silence_ms // self.config.frame_ms
        vad = VoiceActivityDetector(self.config.vad_rms_threshold, silence_frames)
        frames: queue.Queue[bytes] = queue.Queue(maxsize=200)

        def callback(indata: Any, frame_count: int, timing: Any, status: Any) -> None:
            del frame_count, timing
            if status:
                return
            with suppress(queue.Full):
                frames.put_nowait(bytes(indata))

        collected: list[bytes] = []
        started = time.monotonic()
        try:
            with sounddevice.RawInputStream(
                samplerate=self.config.sample_rate,
                blocksize=frame_samples,
                device=self.config.input_device,
                channels=1,
                dtype="int16",
                callback=callback,
            ):
                while not stop_requested.is_set():
                    if time.monotonic() - started >= self.config.max_seconds:
                        break
                    try:
                        frame = frames.get(timeout=0.1)
                    except queue.Empty:
                        continue
                    collected.append(frame)
                    _, finished = vad.accept(frame)
                    if finished:
                        break
        except Exception as exc:
            raise VoiceCaptureError(f"Microphone capture failed: {exc}") from exc
        pcm = b"".join(collected)
        duration_ms = len(pcm) * 1_000 // (self.config.sample_rate * 2)
        return CapturedAudio(pcm, self.config.sample_rate, duration_ms, vad.speech_started)
