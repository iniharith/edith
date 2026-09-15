# Local Voice

The optional voice track adds bounded, push-to-talk turns without adding a cloud runtime dependency.
It supports multilingual Faster-Whisper recognition, including English and Bahasa Melayu,
and Windows SAPI speech synthesis using voices already installed on the machine.

## Data flow

```text
explicit CLI permission
  -> in-memory 16 kHz mono PCM capture
  -> RMS speech/silence detection
  -> pinned local Faster-Whisper model on CPU
  -> optional start-of-transcript “EDITH” gate
  -> bounded local agent with interaction memory disabled for the turn
  -> Windows SAPI speech in a cancellable child process
  -> discard PCM and unload STT model
```

Only one voice turn is captured per command. The current implementation does not provide a continuous
hot microphone or background wake-word engine. The optional wake phrase is checked after
push-to-talk transcription.

## Permission and privacy

- Voice is disabled unless a voice session is deliberately launched.
- `--allow-microphone` is required on each CLI launch. The environment equivalent is
  `EDITH_MICROPHONE_ALLOWED=true`.
- The CLI prints `MICROPHONE ACTIVE` while capture is active and `MICROPHONE OFF` after it
  ends.
- PCM audio exists only in process memory and EDITH does not write it to disk.
- Agent interaction memory lookup and storage are disabled for voice turns.
- Text transcripts default to no retention. `--retain-transcript` stores only recognized
  text, language, confidence, task ID, and timestamp in `data/voice-transcripts.db`.
- Transcript retention rejects text matching EDITH's secret detector.
- Audio and model inference have no cloud fallback. Model download occurs only through the
  explicit one-time setup command.

## Setup and diagnostics

```powershell
.\INSTALL-EDITH-VOICE.ps1
.\SETUP-VOICE-MODEL.ps1
& .\.venv\Scripts\edith-voice.exe devices
& .\.venv\Scripts\edith-voice.exe voices
```

`SETUP-VOICE-MODEL.ps1` downloads the pinned `Systran/faster-whisper-base` snapshot and
writes file hashes to `models/manifests/faster-whisper-base-local.json`. Runtime loading
sets `local_files_only=True`.

## Use

```powershell
$env:EDITH_WORKSPACES = "C:\path\to\project"
& .\.venv\Scripts\edith-voice.exe listen `
  --workspace $env:EDITH_WORKSPACES `
  --allow-microphone `
  --wake-phrase
```

To select devices and voices:

```powershell
$env:EDITH_VOICE_DEVICE = "1"
$env:EDITH_TTS_VOICE = "Microsoft Zira Desktop"
```

List, export, or delete retained text:

```powershell
& .\.venv\Scripts\edith-voice.exe transcripts list --workspace $env:EDITH_WORKSPACES
& .\.venv\Scripts\edith-voice.exe transcripts export --workspace $env:EDITH_WORKSPACES
& .\.venv\Scripts\edith-voice.exe transcripts delete --workspace $env:EDITH_WORKSPACES
```

Exports are restricted to the approved workspace. Use `--id N` to delete one transcript.

## Safety and limitations

- Tool permissions, exact approval, workspace confinement, emergency stop, and verification
  gates are unchanged. Voice never bypasses them.
- A voice task waiting for approval announces its task ID; approval must happen through the
  local API or non-voice interface.
- The recognizer runs on CPU so it does not compete with the 4 GB GPU-resident coding model.
- Recognition accuracy depends on microphone quality, accent, noise, and code-switching.
- SAPI language quality depends on locally installed Windows voices. EDITH does not install
  a cloud voice or send synthesis text over the network.
- Windows child processes still run with the user's OS permissions; voice support does not add an
  OS-level sandbox.
