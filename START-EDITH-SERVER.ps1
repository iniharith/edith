param(
    [Parameter(Position = 0)]
    [string]$Workspace = (Get-Location).Path
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Server = "$Root\.venv\Scripts\edith-server.exe"

if (-not (Test-Path -LiteralPath $Server)) {
    throw 'EDITH is not installed. Run INSTALL-EDITH.ps1 first.'
}

$env:EDITH_WORKSPACES = (Resolve-Path -LiteralPath $Workspace).Path
$env:EDITH_MODEL = 'edith'
$env:EDITH_MODEL_BACKEND = 'gemma4_local'
if (-not $env:EDITH_GEMMA_DEVICE) { $env:EDITH_GEMMA_DEVICE = 'hybrid' }
if (-not $env:OMP_NUM_THREADS) { $env:OMP_NUM_THREADS = '2' }
if (-not $env:MKL_NUM_THREADS) { $env:MKL_NUM_THREADS = '2' }
$env:HF_DEACTIVATE_ASYNC_LOAD = '1'
$env:EDITH_GEMMA_BASE_PATH = Join-Path $Root 'models\base\gemma-4-E2B-it'
$env:EDITH_GEMMA_ADAPTER_PATH = Join-Path $Root 'models\adapters\edith-v0.13'
& $Server
