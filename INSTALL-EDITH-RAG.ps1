$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw 'uv is required but was not found.'
}

& uv sync --project $Root --python 3.12 --extra dev --extra rag --frozen --inexact
if ($LASTEXITCODE -ne 0) {
    throw 'EDITH RAG dependency installation failed.'
}

Write-Host 'EDITH RAG dependencies installed.'
Write-Host 'Run SETUP-EMBEDDING-MODEL.ps1 once while online.'
