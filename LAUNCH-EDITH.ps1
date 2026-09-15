param(
    [Parameter(Position = 0)]
    [string]$Workspace = (Get-Location).Path,
    [Parameter(Position = 1, ValueFromRemainingArguments = $true)]
    [string[]]$Prompt
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Edith = "$Root\.venv\Scripts\edith.exe"
$Base = Join-Path $Root 'models\base\gemma-4-E2B-it'
$Adapter = Join-Path $Root 'models\adapters\edith-v0.13'

if (-not (Test-Path -LiteralPath $Edith)) {
    throw 'EDITH is not installed. Run INSTALL-EDITH.ps1 first.'
}

$env:EDITH_WORKSPACES = (Resolve-Path -LiteralPath $Workspace).Path
$env:EDITH_MODEL = 'edith'
$env:EDITH_MODEL_BACKEND = 'gemma4_local'
if (-not $env:EDITH_GEMMA_DEVICE) { $env:EDITH_GEMMA_DEVICE = 'hybrid' }
if (-not $env:OMP_NUM_THREADS) { $env:OMP_NUM_THREADS = '2' }
if (-not $env:MKL_NUM_THREADS) { $env:MKL_NUM_THREADS = '2' }
$env:HF_DEACTIVATE_ASYNC_LOAD = '1'
$env:EDITH_GEMMA_BASE_PATH = $Base
$env:EDITH_GEMMA_ADAPTER_PATH = $Adapter

if (-not (Test-Path -LiteralPath (Join-Path $Base 'config.json'))) {
    throw "EDITH base checkpoint is missing: $Base"
}
if (-not (Test-Path -LiteralPath (Join-Path $Adapter 'adapter_config.json'))) {
    throw "EDITH adapter is missing: $Adapter"
}

if ($Prompt.Count -gt 0) {
    & $Edith --workspace $env:EDITH_WORKSPACES ($Prompt -join ' ')
} else {
    & $Edith --workspace $env:EDITH_WORKSPACES
}
