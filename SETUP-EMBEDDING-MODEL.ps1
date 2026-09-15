$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Embeddings = "$Root\.venv\Scripts\edith-embeddings.exe"

if (-not (Test-Path -LiteralPath $Embeddings)) {
    throw 'Install RAG dependencies with INSTALL-EDITH-RAG.ps1 first.'
}

& $Embeddings setup --model-path "$Root\models\embeddings\multilingual-minilm-l12-v2"
if ($LASTEXITCODE -ne 0) {
    throw 'Local embedding model setup failed.'
}

Write-Host 'EDITH semantic retrieval is ready for offline use.'
