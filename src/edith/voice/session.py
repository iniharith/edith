from __future__ import annotations

import asyncio
import re
import threading
from collections.abc import Callable

from edith.agent import Agent
from edith.voice.config import VoiceConfig
from edith.voice.contracts import (
    AudioCapture,
    SpeechRecognizer,
    SpeechSynthesizer,
    Transcript,
    VoiceState,
    VoiceTurn,
)
from edith.voice.transcripts import TranscriptStore


class VoiceSession:
    def __init__(
        self,
        config: VoiceConfig,
        capture: AudioCapture,
        recognizer: SpeechRecognizer,
        synthesizer: SpeechSynthesizer,
        agent: Agent,
        transcripts: TranscriptStore,
        on_state: Callable[[VoiceState], None] | None = None,
    ) -> None:
        self.config = config
        self.capture = capture
        self.recognizer = recognizer
        self.synthesizer = synthesizer
        self.agent = agent
        self.transcripts = transcripts
        self.on_state = on_state or (lambda _: None)
        self.state = VoiceState.IDLE if config.enabled else VoiceState.DISABLED
        self._stop = threading.Event()
        self._active: asyncio.Task[object] | None = None

    def _transition(self, state: VoiceState) -> None:
        self.state = state
        self.on_state(state)

    def _wake_command(self, transcript: Transcript) -> str | None:
        text = transcript.text.strip()
        if not self.config.wake_phrase_enabled:
            return text
        pattern = rf"^\s*{re.escape(self.config.wake_phrase)}\b[\s,.:;-]*(.*)$"
        match = re.match(pattern, text, flags=re.IGNORECASE)
        if not match:
            return None
        return match.group(1).strip()

    async def run_once(self) -> VoiceTurn:
        if not self.config.enabled:
            self._transition(VoiceState.DISABLED)
            return VoiceTurn(None, "Voice is disabled.", None, self.state, False)
        if not self.config.microphone_allowed:
            self._transition(VoiceState.PERMISSION_REQUIRED)
            return VoiceTurn(None, "Microphone permission is required.", None, self.state, False)
        self._stop.clear()
        transcript: Transcript | None = None
        try:
            self._transition(VoiceState.LISTENING)
            audio = await asyncio.to_thread(self.capture.capture, self._stop)
            if self._stop.is_set():
                self._transition(VoiceState.INTERRUPTED)
                return VoiceTurn(None, "Voice capture interrupted.", None, self.state, False)
            if not audio.speech_detected:
                self._transition(VoiceState.IDLE)
                return VoiceTurn(None, "No speech detected.", None, self.state, False)
            self._transition(VoiceState.SPEECH_DETECTED)
            self._transition(VoiceState.TRANSCRIBING)
            transcript = await asyncio.to_thread(self.recognizer.transcribe, audio)
            self.recognizer.unload()
            command = self._wake_command(transcript)
            if command is None:
                self._transition(VoiceState.IDLE)
                return VoiceTurn(transcript, "Wake phrase not detected.", None, self.state, False)
            if not command:
                self._transition(VoiceState.IDLE)
                return VoiceTurn(transcript, "Say a command after EDITH.", None, self.state, False)

            self._transition(VoiceState.THINKING)
            agent_task = asyncio.create_task(self.agent.run(command, retain_memory=False))
            self._active = agent_task
            result = await agent_task
            self._active = None
            retained = False
            if self.config.transcript_retention == "local":
                retained = self.transcripts.add(
                    self.agent.tools.workspace, transcript, result.task_id
                )
            response = result.content
            if result.status == "waiting_approval":
                response = (
                    f"Permission is required for task {result.task_id}. Use the local CLI or API."
                )
            self._transition(VoiceState.SPEAKING)
            await self.synthesizer.speak(response)
            self._transition(VoiceState.IDLE)
            return VoiceTurn(transcript, response, result.task_id, self.state, retained)
        except asyncio.CancelledError:
            self._stop.set()
            self.synthesizer.stop()
            self.recognizer.unload()
            self._transition(VoiceState.INTERRUPTED)
            return VoiceTurn(transcript, "Voice request interrupted.", None, self.state, False)
        except Exception as exc:
            self._stop.set()
            self.synthesizer.stop()
            self.recognizer.unload()
            self._transition(VoiceState.ERROR)
            return VoiceTurn(transcript, f"Voice pipeline failed: {exc}", None, self.state, False)

    def interrupt(self) -> None:
        self._stop.set()
        self.synthesizer.stop()
        if self._active and not self._active.done():
            self._active.cancel()
        self._transition(VoiceState.INTERRUPTED)
