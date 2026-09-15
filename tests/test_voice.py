from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from edith.agent import AgentResult
from edith.voice.config import VoiceConfig
from edith.voice.contracts import CapturedAudio, Transcript, VoiceState
from edith.voice.session import VoiceSession
from edith.voice.transcripts import TranscriptStore
from edith.voice.vad import VoiceActivityDetector, pcm16_rms


class FakeCapture:
    def __init__(self, speech: bool = True) -> None:
        self.calls = 0
        self.speech = speech

    def capture(self, stop_requested) -> CapturedAudio:
        self.calls += 1
        return CapturedAudio(b"\x01\x00" * 160, 16_000, 10, self.speech)


class FakeRecognizer:
    def __init__(self, text: str = "EDITH semak projek") -> None:
        self.text = text
        self.unloads = 0

    def transcribe(self, audio: CapturedAudio) -> Transcript:
        return Transcript(self.text, "ms", 0.9, audio.duration_ms)

    def unload(self) -> None:
        self.unloads += 1


class FakeSynthesizer:
    def __init__(self) -> None:
        self.spoken: list[str] = []
        self.stopped = False

    async def speak(self, text: str) -> None:
        self.spoken.append(text)

    def stop(self) -> None:
        self.stopped = True


class FakeAgent:
    def __init__(self, workspace: Path, status: str = "completed") -> None:
        self.tools = SimpleNamespace(workspace=workspace)
        self.status = status
        self.calls: list[tuple[str, bool]] = []

    async def run(self, text: str, retain_memory: bool = True) -> AgentResult:
        self.calls.append((text, retain_memory))
        return AgentResult("Selesai.", 1, (), "task-1", self.status)


def make_session(
    tmp_path: Path,
    config: VoiceConfig,
    text: str = "EDITH semak projek",
    status: str = "completed",
):
    capture = FakeCapture()
    recognizer = FakeRecognizer(text)
    synthesizer = FakeSynthesizer()
    agent = FakeAgent(tmp_path, status)
    states: list[VoiceState] = []
    session = VoiceSession(
        config,
        capture,
        recognizer,
        synthesizer,
        agent,  # type: ignore[arg-type]
        TranscriptStore(tmp_path / "transcripts.db"),
        states.append,
    )
    return session, capture, recognizer, synthesizer, agent, states


@pytest.mark.asyncio
async def test_voice_session_runs_without_agent_memory_or_retention(tmp_path: Path) -> None:
    config = VoiceConfig(enabled=True, microphone_allowed=True, wake_phrase_enabled=True)
    session, _, recognizer, synthesizer, agent, states = make_session(tmp_path, config)
    result = await session.run_once()
    assert agent.calls == [("semak projek", False)]
    assert synthesizer.spoken == ["Selesai."]
    assert recognizer.unloads == 1
    assert not result.retained
    assert states == [
        VoiceState.LISTENING,
        VoiceState.SPEECH_DETECTED,
        VoiceState.TRANSCRIBING,
        VoiceState.THINKING,
        VoiceState.SPEAKING,
        VoiceState.IDLE,
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("config", "expected"),
    [
        (VoiceConfig(), VoiceState.DISABLED),
        (VoiceConfig(enabled=True), VoiceState.PERMISSION_REQUIRED),
    ],
)
async def test_voice_session_never_captures_without_enablement_and_permission(
    tmp_path: Path, config: VoiceConfig, expected: VoiceState
) -> None:
    session, capture, *_ = make_session(tmp_path, config)
    result = await session.run_once()
    assert result.state == expected
    assert capture.calls == 0


@pytest.mark.asyncio
async def test_wake_phrase_filters_unaddressed_audio(tmp_path: Path) -> None:
    config = VoiceConfig(enabled=True, microphone_allowed=True, wake_phrase_enabled=True)
    session, _, _, synthesizer, agent, _ = make_session(tmp_path, config, "periksa projek")
    result = await session.run_once()
    assert result.response == "Wake phrase not detected."
    assert agent.calls == []
    assert synthesizer.spoken == []


@pytest.mark.asyncio
async def test_transcript_retention_is_explicit_and_secret_safe(tmp_path: Path) -> None:
    config = VoiceConfig(
        enabled=True,
        microphone_allowed=True,
        transcript_retention="local",
    )
    session, *_ = make_session(tmp_path, config, "password=very-private-value")
    result = await session.run_once()
    assert not result.retained
    assert TranscriptStore(tmp_path / "transcripts.db").list(tmp_path) == []


def test_interrupt_stops_capture_and_speech(tmp_path: Path) -> None:
    config = VoiceConfig(enabled=True, microphone_allowed=True)
    session, _, _, synthesizer, _, states = make_session(tmp_path, config)
    session.interrupt()
    assert synthesizer.stopped
    assert session._stop.is_set()
    assert states == [VoiceState.INTERRUPTED]


def test_vad_and_rms_detect_signal_then_silence() -> None:
    signal = (1000).to_bytes(2, "little", signed=True) * 20
    silence = b"\x00\x00" * 20
    vad = VoiceActivityDetector(450, 2)
    assert pcm16_rms(b"") == 0
    assert pcm16_rms(signal) == 1000
    assert vad.accept(signal) == (True, False)
    assert vad.accept(silence) == (False, False)
    assert vad.accept(silence) == (False, True)


def test_transcript_store_is_workspace_scoped_and_deletable(tmp_path: Path) -> None:
    store = TranscriptStore(tmp_path / "voice.db")
    first = tmp_path / "first"
    second = tmp_path / "second"
    transcript = Transcript("hello", "en", 0.8, 200)
    assert store.add(first, transcript, "task")
    assert store.add(second, transcript, None)
    assert len(store.list(first)) == 1
    assert store.delete(first) == 1
    assert store.list(first) == []
    assert len(store.list(second)) == 1
