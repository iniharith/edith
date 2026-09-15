# EDITH Pet

A small always-on-top desktop pet that floats over any window and chats with the
local EDITH service. It looks like a character by default and can switch to a
ChatGPT-style glowing orb or a minimal dot.

## Features

- Frameless, transparent, always-on-top window that stays over other apps and is draggable anywhere.
- Three looks switched from the `◎` menu: **PET** (animated character), **ORB** (glowing orb), **DOT** (minimal dot).
- **Hold `◉` to talk** — push-to-talk voice is transcribed by the local EDITH
  service and answered locally; nothing is recorded or uploaded.
- **Tap `✎`** to type a question to EDITH.
- Replies appear in a speech bubble; tap `♪` to have them read aloud with a
  local Windows voice (English / Bahasa Melayu).
- Reuses the running EDITH loopback service when one exists and starts it
  otherwise; the pet pairs itself on launch like the desktop app.

## Run

```powershell
.\LAUNCH-EDITH-PET.ps1
```

## Build

From the repository folder:

```powershell
npm.cmd ci --prefix apps/pet
npm.cmd run test --prefix apps/pet
npm.cmd run build --prefix apps/pet
```

Output: `apps/pet/dist/EDITH-Pet.exe`. `LAUNCH-EDITH-PET.ps1` uses this binary
when present and falls back to the desktop app's Electron for development.

## Security

The pet window is sandboxed the same way as the desktop app: Node integration is
disabled, context isolation is on, external navigation and subframes are
blocked, and a local Content-Security-Policy is applied. Microphone access
requires an explicit permission prompt. Audio is transcribed by EDITH in short
non-retained segments over the loopback service; the pet sends no chats with
learning enabled and does not request network or computer control.

The pet UI is served by the EDITH service at `/pet`; the container itself never
holds an API token and only talks to the paired display session.