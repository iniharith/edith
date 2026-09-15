from __future__ import annotations

import math
from array import array


def pcm16_rms(frame: bytes) -> int:
    if not frame:
        return 0
    samples = array("h")
    samples.frombytes(frame)
    if not samples:
        return 0
    return int(math.sqrt(sum(sample * sample for sample in samples) / len(samples)))


class VoiceActivityDetector:
    def __init__(self, threshold: int, silence_frames: int) -> None:
        self.threshold = threshold
        self.silence_frames = max(1, silence_frames)
        self.speech_started = False
        self._silence = 0

    def accept(self, frame: bytes) -> tuple[bool, bool]:
        speech = pcm16_rms(frame) >= self.threshold
        if speech:
            self.speech_started = True
            self._silence = 0
        elif self.speech_started:
            self._silence += 1
        finished = self.speech_started and self._silence >= self.silence_frames
        return speech, finished
