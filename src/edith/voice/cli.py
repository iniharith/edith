from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path

from edith.config import Settings
from edith.runtime import approved_workspace, build_voice_session
from edith.voice.capture import MicrophoneCapture
from edith.voice.config import VoiceConfig
from edith.voice.contracts import VoiceState
from edith.voice.transcripts import TranscriptStore
from edith.voice.tts import WindowsSapiSynthesizer

ROOT = Path(__file__).resolve().parents[3]
STT_REVISION = "ebe41f70d5b6dfa9166e2c581c45c9c0cfc57b66"


def _visible_state(state: VoiceState) -> None:
    labels = {
        VoiceState.LISTENING: "MICROPHONE ACTIVE",
        VoiceState.SPEECH_DETECTED: "SPEECH DETECTED",
        VoiceState.TRANSCRIBING: "TRANSCRIBING LOCALLY",
        VoiceState.THINKING: "EDITH THINKING",
        VoiceState.SPEAKING: "SPEAKER ACTIVE",
        VoiceState.INTERRUPTED: "VOICE INTERRUPTED",
        VoiceState.IDLE: "MICROPHONE OFF",
        VoiceState.ERROR: "VOICE ERROR",
        VoiceState.PERMISSION_REQUIRED: "MICROPHONE PERMISSION REQUIRED",
        VoiceState.DISABLED: "VOICE DISABLED",
    }
    print(f"[VOICE: {labels[state]}]")


def _setup_model(path: Path) -> None:
    try:
        from huggingface_hub import snapshot_download
    except ImportError as exc:
        raise RuntimeError("Install the EDITH voice dependency group first") from exc
    path.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id="Systran/faster-whisper-base",
        revision=STT_REVISION,
        local_dir=path,
    )
    files = {}
    model_files = (
        item for item in path.rglob("*") if item.is_file() and ".cache" not in item.parts
    )
    for model_file in sorted(model_files):
        files[model_file.relative_to(path).as_posix()] = hashlib.sha256(
            model_file.read_bytes()
        ).hexdigest()
    manifest = {
        "schema_version": 1,
        "name": "faster-whisper-base-local",
        "source": "Systran/faster-whisper-base",
        "revision": STT_REVISION,
        "license": "MIT",
        "backend": "faster-whisper",
        "device": "CPU",
        "compute_type": "int8",
        "sample_rate": 16000,
        "files_sha256": files,
    }
    manifest_path = ROOT / "models" / "manifests" / "faster-whisper-base-local.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8")
    print(f"Local STT model ready: {path}")


async def _listen(args: argparse.Namespace) -> int:
    settings = Settings.from_env()
    workspace = approved_workspace(args.workspace, settings.allowed_workspaces)
    base = VoiceConfig.from_env(ROOT)
    config = replace(
        base,
        enabled=True,
        microphone_allowed=bool(args.allow_microphone),
        wake_phrase_enabled=bool(args.wake_phrase),
        transcript_retention="local" if args.retain_transcript else "none",
    )
    if not args.allow_microphone:
        print("Refusing to open microphone without --allow-microphone.")
        return 2
    session = build_voice_session(settings, workspace, config, _visible_state)
    print("Press Enter to begin one local voice turn. Ctrl+C interrupts. No raw audio is saved.")
    input()
    try:
        result = await session.run_once()
    except KeyboardInterrupt:
        session.interrupt()
        return 130
    print(f"Transcript: {result.transcript.text if result.transcript else '[none]'}")
    print(f"EDITH: {result.response}")
    print(f"Transcript retained: {result.retained}")
    return 0 if result.state == VoiceState.IDLE else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="EDITH local voice controls")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("devices")
    subparsers.add_parser("voices")
    setup = subparsers.add_parser("setup")
    setup.add_argument(
        "--model-path", default=str(ROOT / "models" / "voice" / "faster-whisper-base")
    )
    speak = subparsers.add_parser("speak")
    speak.add_argument("text")
    listen = subparsers.add_parser("listen")
    listen.add_argument("--workspace", default=str(Path.cwd()))
    listen.add_argument("--allow-microphone", action="store_true")
    listen.add_argument("--wake-phrase", action="store_true")
    listen.add_argument("--retain-transcript", action="store_true")
    transcripts = subparsers.add_parser("transcripts")
    transcripts.add_argument("action", choices=("list", "delete", "export"))
    transcripts.add_argument("--workspace", default=str(Path.cwd()))
    transcripts.add_argument("--id", type=int)
    transcripts.add_argument("--output", default="edith-transcripts.jsonl")
    args = parser.parse_args()

    if args.command == "devices":
        print(json.dumps(MicrophoneCapture.devices(), indent=2, default=str))
        return
    if args.command == "voices":
        print(json.dumps(WindowsSapiSynthesizer.voices(), indent=2))
        return
    if args.command == "setup":
        _setup_model(Path(args.model_path).resolve())
        return
    if args.command == "speak":
        config = VoiceConfig.from_env(ROOT)
        asyncio.run(WindowsSapiSynthesizer(config.tts_voice, config.tts_rate).speak(args.text))
        return
    if args.command == "listen":
        raise SystemExit(asyncio.run(_listen(args)))

    settings = Settings.from_env()
    workspace = approved_workspace(args.workspace, settings.allowed_workspaces)
    store = TranscriptStore(settings.data_dir / "voice-transcripts.db")
    if args.action == "list":
        print(json.dumps(store.list(workspace), ensure_ascii=False, indent=2))
    elif args.action == "delete":
        print(f"Deleted {store.delete(workspace, args.id)} transcript(s).")
    else:
        output = (workspace / args.output).resolve()
        if not output.is_relative_to(workspace):
            parser.error("Transcript export must remain inside the approved workspace")
        print(f"Exported {store.export(workspace, output)} transcript(s) to {output}.")


if __name__ == "__main__":
    main()
