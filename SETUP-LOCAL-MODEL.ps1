$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

$Checkpoint = Join-Path $Root 'models\edith\edith-v2\checkpoint.pt'
if (-not (Test-Path -LiteralPath $Checkpoint)) {
    throw "EDITH Zero checkpoint is missing: $Checkpoint. Prepare the approved corpus and train the standalone model first."
}

Write-Host "Standalone EDITH checkpoint is ready: $Checkpoint"
