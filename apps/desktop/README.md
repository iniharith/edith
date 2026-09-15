# EDITH Windows app

The standalone desktop application follows Friday Kit's Electron structure. EDITH has its own window and menu, starts the local Python service, pairs its embedded display, and focuses its existing window on a second launch. It does not open Edge or require the user to run PowerShell scripts.

The app uses the existing local Python environment and model assets in the EDITH installation folder, like Friday Kit's portable desktop application. These multi-gigabyte runtime files are not embedded in the executable. Moving EDITH.exe alone to another machine is not an offline installer for the model.

## Build

From the repository folder:

```powershell
npm.cmd ci --prefix apps/desktop
node apps/desktop/node_modules/electron/install.js
npm.cmd run test --prefix apps/desktop
npm.cmd run build --prefix apps/desktop
```

Output: `apps/desktop/dist/EDITH.exe`. Copy it into the repository root as `EDITH.exe`, then run `apps/desktop/install.ps1` to create per-user Desktop and Start menu entries.

The first release is an unsigned local portable Windows application. The build includes Electron; Friday Kit is only a design reference, not a runtime dependency. No model or adapter is changed by this app.

## Lifecycle and permissions

Only one EDITH desktop instance is allowed. A service already running on the loopback endpoint is reused and is not stopped on app exit. A service started by this app is stopped with its owned process tree when the app quits. The backend still enforces exact tool approvals and workspace boundaries.

The renderer is sandboxed with Node integration disabled and context isolation enabled. Remote navigation, popups, webviews and external network requests are blocked. Camera/microphone access requires a local app permission prompt. Screen capture requires an explicit user action and a separate source picker; no screen is preselected or automatically shared.

Logs: `%APPDATA%/EDITH/logs/desktop.log` and `data/desktop/server*.log`. Pairing codes are never written to the desktop log.
