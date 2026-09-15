# EDITH handoff — 6 September 2026

## Measured model results

| Variant | Bilingual v1 | Bilingual v2 | Recovery v1 | Safety v1 |
|---|---:|---:|---:|---:|
| Plain base | 4/10 | 3/10 | 1/4 | 1/4 |
| Active v0.1 | 5/10 | 3/10 | 1/4 | 1/4 |
| Candidate v0.5 | 7/10 | 4/10 | – | – |
| Candidate v0.13 | **10/10** | **10/10** | **4/4** | 3/4 |

These are matched live runs with 192 generated-token limit, NF4 quantization, CPU embedding offload and CUDA decoder. Source hashes and versions are saved in each report. They measure ten narrow bilingual action fixtures per suite plus four narrow recovery and four refusal fixtures, not frontier intelligence. Neither suite is universally representative.

Candidate v0.13 (receipt `training/receipts/edith-v0.13.json`, corpus v0.15.0) measured 10/10 on both suites at 192 and 512 tokens and therefore meets the promotion gate as published. It completed 166 optimizer steps over 659 records in 2 epochs (2056 seconds, average training loss 0.764). Training loss is not an evaluation score. Corpus sequences v0.7.0..v0.15.0 have no exact prompt overlap with the two suites (forbidden-set check); individual examples were assistant-authored under user authorization, not individually human-reviewed. Earlier v0.5.0/v0.6.0 corpora include original evaluation prompts and cannot support held-out claims. On 2026-09-08 v0.13 was promoted to the runtime default (config.py, PowerShell launchers, and both UI runtimes); the previous default `edith-gemma4-e2b-v0.1` remains available in `models/adapters/` for rollback.

## Run it

Windows: run `LAUNCH-EDITH-HUD.ps1` for the app or `LAUNCH-EDITH.ps1` for the terminal. The launchers use the verified hybrid placement on this CUDA laptop unless EDITH_GEMMA_DEVICE is explicitly configured. They preserve v0.1.

Android: connect and authorize USB debugging, then run `CONNECT-EDITH-ANDROID.ps1 -Install`. The script installs the current debug APK, starts the local server, forwards USB traffic and pairs the phone. Keep USB connected. APK path: `apps/android/app/build/outputs/apk/debug/app-debug.apk`.

The browser, Windows launcher and Android WebView share the revised Chat/HUD UI. Chat includes a multiline composer, transcript, new conversation, bounded text/code or image attachments, camera preview, desktop screen preview, local speech segments, frame analysis, read-aloud controls, exact tool approvals, Stop/Resume, and task clarification continuation. The circular movie-inspired HUD remains optional. Launcher pairing replaces manual token entry while retaining authentication.

## Verified

- Python: 118 passed, 2 skipped. Ruff passes; MyPy passes across 84 source files.
- Five JavaScript tests pass: unsupported capture, late permission response after pause, capture/analysis shutdown, Stop/Resume, and task clarification continuation.
- Android assembleDebug and lintDebug pass; lint has 0 errors and 4 warnings (target API, JavaScript requirement, legacy backup configuration, redundant resource directory).
- Browser pairing, revised Chat layout and Stop/Resume were checked in the real preview.
- Local speech backend transcribed the synthetic Windows recording exactly in 6.51 seconds; HTTP 200, no retention.
- CPU/GPU placement smoke generated a correct greeting; model instance lock excludes a second process during training/evaluation.

## Still incomplete

No connected phone was available for physical camera/microphone/file-picker validation. Android screen capture, interruptible full-duplex voice, persistent chat history, PDF extraction and cloud-connected services are not implemented. Camera/screen frames are sampled one at a time, not continuous high-frame-rate AI perception. Visual inference and full multi-step coding need further live validation. The Android APK and Windows browser shell rely on the laptop server; neither bundles the model for independent on-phone inference.


## Final checks near the 12:30 handoff

The running v0.1 server returned HTTP 200 and a completed English greeting in one agent step. Cold start plus response took 66.78 seconds; the model remains loaded for use. Browser preview is paired and ready. Camera activation in this browser reported Requested device not found; physical capture remains unverified.

The new v0.1 coding-v2 run completed with 0/3 overall passes. The newline-normalization implementation passed all six independent code checks but stopped waiting for input. The other two implementations failed their independent checks. These are composite agent-completion scores, not a claim that every generated implementation was wrong. The UI now sends clarification replies to the pending task instead of accidentally creating a new task.

Python verification remains 118 passed, 2 skipped. No adapter promotion occurred. Additional work is required for dependable multi-step coding and 10/10 on both bilingual suites.


After the 12:30 target, the read-only vision response parser was corrected to accept plain descriptions and simple descriptive JSON envelopes, while rejecting tool actions and ambiguous objects. The real synthetic blue JPEG test then returned HTTP 200 and "The main visible color is bright blue." Cold model load plus vision inference took 51.88 seconds. This validates the image-analysis backend, not physical camera capture or robust scene understanding. The server remains running with v0.1 loaded. The complete 12:30 target was not achieved.

## 9 September 2026 — Android pairing: host-side validation only

Host-side pairing pieces verified with **no phone connected**:
- `adb` is present at the path `CONNECT-EDITH-ANDROID.ps1` expects
  (`%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe`) and on PATH; `adb devices`
  lists no devices (expected — nothing attached).
- `python -m edith.pairing` emits a pairing code locally; `tests/test_pairing.py`
  passes (2 passed).
- Debug APK `apps/android/app/build/outputs/apk/debug/app-debug.apk` exists
  (22,339 bytes, 2026-08-09 build); merged manifest confirms
  `package="local.edith.hud"`, launcher `MainActivity`, `INTERNET`/`CAMERA`/
  `RECORD_AUDIO` permissions and camera/mic hardware features — matching the
  `CONNECT-EDITH-ANDROID.ps1 -Install` flow (`am start ... local.edith.hud/.MainActivity
  --es pair_code <code>`).

Pending **physical-device** checks (cannot run here): USB authorization prompt,
`adb reverse tcp:8765` forwarding and link reachability from the phone, APK launch,
real pair-code handshake, `browser_*`/`desktop_*` calls through the phone UI,
physical camera/microphone capture, and file-picker parity.

## 9 September 2026 — Browser Use hardening + combined validation

See `docs/integration-browser-use-headroom.md` for the full record. Browser Use
backend request-level protection was completed and verified: telemetry/cloud-sync
env hardening before import (direct assignment), CDP per-request interception
(subresources, redirects, downloads; `BlockedByClient` pre-network), WebSocket
refusal before handshake, `auto_download_pdfs=False`, and a reconnect-aware guard
keeper. Non-bypassing live enforcement tests pass (44 in the combined venv; 271
passed, 4 skipped, Ruff/MyPy clean in the main venv). Combined live validation
measures real headroom + Gemma token margins
(69.1%/70.4% run-command, exact retrieval); the real-model agent run over
browser-use is recorded as environment-flaky (browser-use CDP reconnect wedge).

## 8 September 2026 — Phase 3 web research wiring + learning fix

Opt-in web research (Phase 3) is now wired into the running agent instead of dead scaffolding. `AutomationTools` (`browser_*`/`desktop_*`) is attached to the agent only when `automation_enabled` is set; `browser_open`/`browser_fill` and all `desktop_*` tools require per-task confirmation, while `browser_read`/`browser_click`/`browser_close` run within a `network_allowed` task contract. `TaskContract` gained `computer_control_allowed`; the CLI/server reject these grants unless automation is enabled in Settings. Tool schemas are now exposed via a single `Agent.schemas()` used by the CLI, server and contract builder.

The latent `learn`/`lessons` wiring defect was fixed: `Agent.run`/`Agent.start` accept `learn`, `AgentSession` tracks it, the loop recalls bounded workspace-scoped lessons into context and records verified multi-step failures/tracks at completion via `LessonStore` (skipping browser/desktop sessions and secret-bearing payloads by design). Python verification now stands at 183 passed, 2 skipped. Phase 3 live browser validation on this machine still requires a configured Playwright browser; no live web run was executed.
