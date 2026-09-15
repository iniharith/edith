$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'uv is required but was not found.'
}

& uv sync --project $Root --python 3.12 --extra dev --frozen
if ($LASTEXITCODE -ne 0) {
    throw 'EDITH dependency installation failed.'
}

Write-Host 'EDITH installed locally.'
Write-Host 'Run SETUP-LOCAL-MODEL.ps1 once, then LAUNCH-EDITH.ps1.'
