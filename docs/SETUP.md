# Local setup

Requirements: Python 3.11 or newer. The scaffold has no runtime model, provider, or network dependency.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m unittest discover -s tests -v
```

Copy `.env.example` to `.env` only for local configuration. Do not commit secrets. Model training, web providers, browser automation, voice, and computer control are not enabled by this scaffold.
