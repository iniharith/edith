from __future__ import annotations

import asyncio
import base64
import subprocess


class SpeechSynthesisError(RuntimeError):
    pass


class WindowsSapiSynthesizer:
    def __init__(self, voice: str = "", rate: int = 0) -> None:
        self.voice = voice
        self.rate = rate
        self._process: asyncio.subprocess.Process | None = None

    @staticmethod
    def _encoded(value: str) -> str:
        return base64.b64encode(value.encode("utf-8")).decode("ascii")

    @classmethod
    def voices(cls) -> list[str]:
        script = (
            "Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            "$s.GetInstalledVoices()|ForEach-Object{$_.VoiceInfo.Name}"
        )
        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                check=True,
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise SpeechSynthesisError(f"Could not enumerate Windows SAPI voices: {exc}") from exc
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]

    async def speak(self, text: str) -> None:
        if not text.strip():
            return
        encoded_text = self._encoded(text)
        encoded_voice = self._encoded(self.voice)
        script = (
            "Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            f"$s.Rate={self.rate};"
            f"$v=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{encoded_voice}'));"
            "if($v){$s.SelectVoice($v)};"
            f"$t=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{encoded_text}'));"
            "$s.Speak($t)"
        )
        try:
            self._process = await asyncio.create_subprocess_exec(
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-Command",
                script,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            _, stderr = await self._process.communicate()
        except OSError as exc:
            raise SpeechSynthesisError(f"Could not start Windows SAPI: {exc}") from exc
        finally:
            process = self._process
            self._process = None
        if process and process.returncode:
            raise SpeechSynthesisError(stderr.decode("utf-8", errors="replace")[-2_000:])

    def stop(self) -> None:
        if self._process and self._process.returncode is None:
            self._process.kill()
