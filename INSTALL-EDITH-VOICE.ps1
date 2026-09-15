$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'uv is required but was not found.'
}

& uv sync --project $Root --python 3.12 --extra dev --extra voice --frozen --inexact
if ($LASTEXITCODE -ne 0) {
    throw 'EDITH voice dependency installation failed.'
}

Write-Host 'EDITH voice dependencies installed.'
Write-Host 'Run SETUP-VOICE-MODEL.ps1 once while online.'
