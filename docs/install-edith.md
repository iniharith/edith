# Install EDITH

## Artifacts and verification (9 September 2026)

- Windows desktop (electron-builder 26.15.3, electron 44.0.0, win32 x64):
  - `apps\desktop\dist\EDITH-Setup.exe` — NSIS installer, 99,780,753 bytes.
  - `apps\desktop\dist\EDITH.exe` — portable build, 99,567,260 bytes.
  - Both start with the `MZ` PE header (validated this date). Unsigned
    (`signExecutable: false`) — verify they are local builds before running.
  - Rebuild: `cd apps\desktop` then `npm run build` (runs
    `electron-builder --win portable nsis --x64`; requires bundled node modules:
    the existing `electron-install.log` shows npm package installation).
- Android: `apps\android\app\build\outputs\apk\debug\app-debug.apk`, 22,339 bytes,
  `PK` zip header (validated this date); merged manifest confirms
  `local.edith.hud` with launcher `MainActivity`. Rebuild:
  `cd apps\android` then `gradlew.bat assembleDebug`.
- These artifacts were built 2026-08-09. Today's backend changes (hardened
  browser-use backend, optional headroom compression) are pip-installed packages
  used by the local EDITH server; the desktop shell and APK load the interface
  from that server, so no installer rebuild was required for them.

## Windows: one installed app

1. Run `apps\desktop\dist\EDITH-Setup.exe` inside your EDITH project folder.
2. Choose the installation folder and complete Setup.
3. Open **EDITH** from the Desktop or Start menu. It starts and pairs with the local backend automatically.

Keep `C:\Users\ROG\Documents\edith`: this contains your Python environment, model weights, adapters, and local data. The installer packages the desktop application; it does **not** bundle the large model or create a fresh Python environment on another computer. If asked to choose an EDITH folder, select this project folder.

`apps\desktop\dist\EDITH.exe` is the portable alternative. The installer is currently unsigned; verify that it is your locally built copy before running it. Uninstalling the desktop application does not remove the project or models.

## Android: install and pair by USB

1. Enable Developer options and USB debugging on your Android phone.
2. Connect the phone with a data-capable USB cable. Unlock it and accept its USB debugging authorization prompt.
3. Double-click `INSTALL-ANDROID.cmd` in the project folder. It installs the APK, establishes the USB connection, creates a short-lived pairing code, and opens EDITH automatically.
4. Accept camera/microphone access only when you use those features. Keep the laptop awake and USB connected.

To reconnect without reinstalling, run in PowerShell:

```powershell
.\CONNECT-EDITH-ANDROID.ps1
```

If several Android devices are connected, specify the device shown by `adb devices`:

```powershell
.\CONNECT-EDITH-ANDROID.ps1 -Serial YOUR_DEVICE_SERIAL -Install
```

The APK is `apps\android\app\build\outputs\apk\debug\app-debug.apk`. Installing that file alone does not establish the USB tunnel or pairing. This is a development APK; wireless pairing and an independent on-phone model are not included.

## Live updates and privacy

Windows, web, and Android use the same local backend. Paired main displays automatically join one shared conversation for the selected workspace. Text messages, running state, clarification questions, pending permission requests, and completed answers appear on all paired main displays. You can approve a request or answer a clarification from either display. A second submission is rejected while the shared request is running.

Choose **New chat** to clear the shared display transcript and start a new conversation on all paired displays for that workspace. Finish or cancel pending work first. Only the most recent 80 displayed messages are kept; shared display history is held in server memory, not written to a new chat-history file. Restarting the backend clears it. Existing task/audit records and saved lessons follow their separate retention settings.

Authenticated long-poll connections wake when state changes, with reconnect backoff from 0.5 to 10 seconds after failure. Messages and permission arguments are shared with your paired displays, so pair only devices you control. Camera feeds, visual-analysis messages, microphone audio, and floating-pet conversations remain local to their display. Ordinary microphone transcriptions submitted as coding chat follow the shared chat path. Model inference and disconnected-device latency are separate; zero-delay responses are not guaranteed.

The Windows app and APK load the interface from the laptop, so this shared-chat update needs no new APK installation. Restart EDITH's backend and reconnect the displays to activate an updated server. Do not interrupt an active task to do this.

Pairing exchanges a temporary code for an HttpOnly local session cookie. You do not copy an API token into the app. Authentication remains necessary because EDITH can access your approved files and tools. An expired pairing link can be replaced by reopening the Windows app or rerunning the Android connection script.

## Troubleshooting

- **No Android device:** unlock it, approve USB debugging, and try another USB data cable. The installation script reports a connection error instead of continuing.
- **Pairing expired:** rerun the connection script. Do not paste or share pairing codes.
- **Phone loses connection:** reconnect USB and rerun the connection script; the current setup uses a USB tunnel.
- **Slow replies:** model training and inference share your laptop's limited GPU/RAM. Avoid running a second model while training is active.
- **APK crashes:** preserve the crash log with `adb logcat -b crash -d`; do not assume a successful build proves camera/microphone operation on the phone.
