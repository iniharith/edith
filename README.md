# EDITH

EDITH is a local-first, English/Bahasa Melayu coding assistant. The default runtime
uses the locally trained EDITH adapter and does not require Ollama, cloud APIs, or a
remote model server.

## Current capabilities

- Standalone EDITH student with a no-server runtime boundary
- PNG, JPEG, and WebP understanding from workspace-relative files
- English and Bahasa Melayu interaction
- File discovery, reading, regex search, directory/file creation, and exact replacement
- Allowlisted build/test commands and read-only Git inspection
- Optional workspace-scoped interaction history with secret rejection, disabled by default
- Direct terminal chat and an authenticated loopback-only FastAPI service
- Typed task contracts, task state, policy decisions, exact approvals, and emergency stop
- Resumable in-process agent sessions with plan, tool, clarification, and final actions
- Central tool broker with actual changed-file detection and mutation verification gates
- Incremental local repository mapping with Python AST and full-stack declaration discovery
- Workspace-isolated SQLite FTS5 retrieval and symbol search
- Hybrid lexical/vector repository retrieval with file hashes and line provenance
- CPU-only multilingual ONNX embeddings for English and Bahasa Melayu
- Language-aware English/Malaysian Bahasa Melayu conversation context and bilingual approvals
- Explicit DPAPI-encrypted personal memory with review, correction, export, and deletion
- DPAPI-encrypted local API credential with automatic plaintext-token migration
- SHA-256 guarded atomic patches that reject stale or ambiguous edits
- Two-part completion gate requiring tests/builds plus independent file rereads
- Provider-independent model registry and one-at-a-time model job queue
- Manual GPT-5.6 Luna Fast teacher import with executable verification and human review
- Versioned JSONL datasets, checksummed manifests, QLoRA dry-run plans, and held-out evaluation
- Explicit untrusted local-teacher candidate generation; candidates never enter training automatically
- Permission-gated push-to-talk with local multilingual STT and offline Windows SAPI speech
- No raw voice recording and no transcript retention unless explicitly enabled
- No cloud fallback, telemetry, remote binding, deletion tool, or unrestricted shell

## Install

Open PowerShell in this directory:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\INSTALL-EDITH.ps1
.\SETUP-LOCAL-MODEL.ps1
```

`SETUP-LOCAL-MODEL.ps1` checks for the locally trained EDITH Zero checkpoint. It does
not download or start a model server. The script fails until this checkpoint exists.

Optional voice setup performs a separate, pinned Faster-Whisper model download:

```powershell
.\INSTALL-EDITH-VOICE.ps1
.\SETUP-VOICE-MODEL.ps1
```

After setup, recognition and synthesis operate locally. Normal startup never downloads a
model or opens the microphone.

Optional semantic retrieval setup installs a pinned multilingual embedding model:

```powershell
.\INSTALL-EDITH-RAG.ps1
.\SETUP-EMBEDDING-MODEL.ps1
```

The embedding model runs through ONNX Runtime on CPU. Model download is setup-only;
normal retrieval is offline.

## Use

Launch standalone EDITH against an approved project:

```powershell
.\LAUNCH-EDITH.ps1 "C:\path\to\project"
```

One-shot request:

```powershell
.\LAUNCH-EDITH.ps1 "C:\path\to\project" "Inspect this project and run its tests"
```

This uses only the downloaded local base model and EDITH adapter. It does not contact
Hugging Face, Ollama, or any remote model service at runtime.

Vision request using a path relative to the project:

```powershell
$env:EDITH_WORKSPACES = "C:\path\to\project"
.\.venv\Scripts\edith.exe --workspace $env:EDITH_WORKSPACES --image "screenshots\error.png" "Explain this error"
```

Local API:

```powershell
.\START-EDITH-SERVER.ps1 "C:\path\to\project"
```

The API binds only to `127.0.0.1:8765`. Its bearer token is encrypted for the current
Windows user at `data\api-token.dpapi`. Reveal it locally with `edith-token`. The primary
endpoint is `POST /v1/chat`:

```json
{
  "message": "Fix the failing test",
  "workspace": "C:\\path\\to\\project",
  "images": ["screenshots/error.png"],
  "retain_memory": true
}
```

Task approval and resume endpoints are documented in `docs/phase-2-agent.md`.

Floating desktop pet that talks to the same local service:

```powershell
.\LAUNCH-EDITH-PET.ps1
```

The pet is a standalone always-on-top window with three looks (character, orb,
dot), push-to-talk voice, and text replies. Build steps are in
`apps/pet/README.md`.

Repository mapping, retrieval, patching, and verification are documented in
`docs/phase-3-repository-intelligence.md`.

Repository index CLI:

```powershell
$env:EDITH_WORKSPACES = "C:\path\to\project"
& .\.venv\Scripts\edith-index.exe map --workspace $env:EDITH_WORKSPACES
& .\.venv\Scripts\edith-index.exe symbols MyClass --workspace $env:EDITH_WORKSPACES
& .\.venv\Scripts\edith-index.exe search "failing parser" --workspace $env:EDITH_WORKSPACES
```

Encrypted personal memory is changed only through explicit commands:

```powershell
& .\.venv\Scripts\edith-memory.exe add "I prefer pytest for Python" --kind preference
& .\.venv\Scripts\edith-memory.exe list --workspace $env:EDITH_WORKSPACES
& .\.venv\Scripts\edith-memory.exe correct MEMORY_ID --text "I prefer unittest"
& .\.venv\Scripts\edith-memory.exe delete MEMORY_ID
```

Use `edith --no-memory` or API `"retain_memory": false` to disable memory lookup and
interaction-history storage for a session. Personal memory is never created from a chat
automatically and is permanently excluded from the training pipeline. See
`docs/phase-5-memory-rag.md`.

Phase 6 bilingual behavior and its synthetic evaluation boundary are documented in
`docs/phase-6-bilingual.md`. Run `edith-bilingual-eval --track reference` to verify language
routing, identifiers, Malay tool calls, and approval handling. This does not measure broad
bilingual model quality. The current `edith-local` live baseline fails the v1 suite; see
`docs/phase-6-bilingual.md`.

Compare registered local coding candidates with the reproducible initial bake-off:

```powershell
& .\.venv\Scripts\edith-bakeoff.exe
```

See `docs/phase-2-model-bakeoff.md` for scope and measurement limits.
The historical `edith-local` versus `qwen2.5-coder:3b` comparison selected no winner;
those models are not EDITH runtime dependencies.

Voice is disabled by default. A one-turn push-to-talk request requires an explicit flag:

```powershell
$env:EDITH_WORKSPACES = "C:\path\to\project"
& .\.venv\Scripts\edith-voice.exe devices
& .\.venv\Scripts\edith-voice.exe voices
& .\.venv\Scripts\edith-voice.exe listen --workspace $env:EDITH_WORKSPACES --allow-microphone
```

Add `--wake-phrase` to require a command beginning with “EDITH”. Add
`--retain-transcript` only when local transcript history is wanted. Raw microphone audio
is held in memory for the active turn and is never written by EDITH. See
`docs/local-voice.md` for controls, limitations, and transcript deletion/export.

## Security boundary

File tools resolve paths and reject traversal outside the approved workspace.
Commands run without a shell and package installation, publishing, deployment,
authentication, inline Python, and broad PowerShell are blocked.

Running tests or project build scripts still executes code from that project with
your Windows account permissions. This milestone does not provide an OS-level
sandbox, so approve only workspaces whose code you trust.

## Configuration

- `EDITH_MODEL`: standalone model name, default `edith`
- `EDITH_MODEL_BACKEND`: default `standalone_torch`
- `EDITH_MODEL_PATH`: local EDITH checkpoint path
- `EDITH_MODEL_BASE_URL`: unused by the standalone backend
- `EDITH_WORKSPACES`: approved paths separated by Windows `;`
- `EDITH_DATA_DIR`: local private data directory
- `EDITH_MAX_STEPS`: bounded agent steps, default 8 and maximum 16
- `EDITH_COMMAND_TIMEOUT`: command timeout in seconds, default 120
- `EDITH_EMBEDDING_MODEL_PATH`: verified local multilingual ONNX model directory
- `EDITH_EMBEDDING_MANIFEST_PATH`: separately tracked artifact checksum manifest
- `EDITH_SEMANTIC_RETRIEVAL`: enable vector repository retrieval, default `true`
- `EDITH_PERSONAL_MEMORY`: enable explicit personal-memory retrieval, default `true`
- `EDITH_ALLOW_REMOTE_PERSONAL_MEMORY`: separate opt-in for remote model context, default `false`
- `EDITH_INTERACTION_HISTORY`: opt in to plaintext workspace chat history, default `false`
- `EDITH_VOICE_ENABLED`: enable voice sessions, default `false`
- `EDITH_MICROPHONE_ALLOWED`: explicit microphone permission, default `false`
- `EDITH_VOICE_DEVICE`: optional input device index shown by `edith-voice devices`
- `EDITH_STT_MODEL_PATH`: local Faster-Whisper model directory
- `EDITH_WAKE_PHRASE_ENABLED`: require “EDITH” at the start of a recognized command
- `EDITH_TRANSCRIPT_RETENTION`: `none` by default; `local` stores secret-filtered text
- `EDITH_TTS_VOICE`: exact installed Windows SAPI voice name
- `EDITH_TTS_RATE`: Windows SAPI speech rate from `-10` to `10`

## Test

```powershell
& .\.venv\Scripts\python.exe -m pytest
```

## Training pipeline

```powershell
& .\.venv\Scripts\edith-pipeline.exe registry
& .\.venv\Scripts\edith-pipeline.exe demo --approve-synthetic --version v0.1.0
& .\.venv\Scripts\edith-pipeline.exe train-dry-run --version v0.1.0
& .\.venv\Scripts\edith-pipeline.exe evaluate --student edith --task clamp
& .\.venv\Scripts\edith-train.exe train-dry-run --corpus data\zero-corpus\v0.2.0 --output models\edith\edith-v1
```

The current untuned student fails the bundled held-out clamp task. This failure is the
recorded baseline, not an AGI or frontier-capability claim. See
`docs/training-pipeline.md` and `docs/threat-model.md`.

## Not implemented yet

- Actual EDITH Zero training and tokenizer training
- Desktop HUD, continuous wake-word listening, Android client, or LAN access
- OS-level command sandbox

Those are later milestones. This release establishes a small, testable, local-first
agent core instead of claiming unsupported AGI capability.
