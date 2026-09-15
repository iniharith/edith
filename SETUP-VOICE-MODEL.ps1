$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Voice = "$Root\.venv\Scripts\edith-voice.exe"

if (-not (Test-Path -LiteralPath $Voice)) {
    throw 'Install voice dependencies with INSTALL-EDITH-VOICE.ps1 first.'
}

& $Voice setup --model-path "$Root\models\voice\faster-whisper-base"
if ($LASTEXITCODE -ne 0) {
    throw 'Local voice model setup failed.'
}

Write-Host 'EDITH speech recognition is ready for offline use.'
