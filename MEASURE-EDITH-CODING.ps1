param(
    [string]$Adapter = 'models\adapters\edith-v0.13',
    [int]$WaitForTrainingProcess = 0
)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$Base = Join-Path $Root 'models\base\gemma-4-E2B-it'
$Candidate = (Resolve-Path -LiteralPath (Join-Path $Root $Adapter)).Path
if ($WaitForTrainingProcess) {
    $Training = Get-CimInstance Win32_Process -Filter "ProcessId=$WaitForTrainingProcess"
    if ($Training -and $Training.CommandLine -notmatch 'edith\.training\.train_lora') {
        throw 'The supplied process is not an EDITH training job.'
    }
    if ($Training) {
        Write-Host "Waiting for training process $WaitForTrainingProcess to exit before loading any model."
        Wait-Process -Id $WaitForTrainingProcess -ErrorAction SilentlyContinue
    }
}
$Busy = Get-CimInstance Win32_Process | Where-Object {
    $_.Name -match '^python' -and $_.CommandLine -match 'edith\.(training\.train_lora|evaluation\.(coding|cli))'
}
if ($Busy) { throw 'Another training/evaluation job is active. No model was loaded.' }
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$Reports = Join-Path $Root "evaluations\reports\comparison-$Stamp"
New-Item -ItemType Directory -Path $Reports -ErrorAction Stop | Out-Null
$Tracked = @(
    (Join-Path $Candidate 'adapter_model.safetensors'),
    (Join-Path $Candidate 'adapter_config.json'),
    (Join-Path $Root 'evaluations\coding\v2\tasks.jsonl')
)
$Tracked += Get-ChildItem (Join-Path $Root 'src\edith') -Recurse -Filter '*.py' | Select-Object -ExpandProperty FullName
$Tracked += Get-ChildItem (Join-Path $Root 'evaluations\coding\v2\checks') -Filter '*.py' | Select-Object -ExpandProperty FullName
$Before = @(Get-FileHash -LiteralPath $Tracked -Algorithm SHA256 | Select-Object Path,Hash)
$Before | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $Reports 'inputs.json') -Encoding utf8
$env:EDITH_GEMMA_DEVICE = 'hybrid'
$env:PYTHONIOENCODING = 'utf-8'
$env:EDITH_GEMMA_MAX_TOKENS = '512'
$env:EDITH_EVAL_PROGRESS = '1'
$env:OMP_NUM_THREADS = '4'
$env:MKL_NUM_THREADS = '4'
$env:HF_DEACTIVATE_ASYNC_LOAD = '1'
Push-Location -LiteralPath $Root
try {
    foreach ($Variant in @('plain-base', 'edith-candidate')) {
        [string[]]$Selection = if ($Variant -eq 'plain-base') { @('--no-adapter') } else { @('--adapter', $Candidate) }
        $Output = Join-Path $Reports "$Variant.json"
        Write-Host "Running $Variant; report: $Output"
        # Windows PowerShell otherwise treats ordinary native stderr warnings as fatal.
        $ErrorActionPreference = 'Continue'
        try {
            & $Python -u -m edith.evaluation.coding --gemma-base $Base @Selection --variant $Variant --max-steps 12 --output $Output *> (Join-Path $Reports "$Variant.log")
        } finally { $ErrorActionPreference = 'Stop' }
        if ($LASTEXITCODE -notin @(0, 2) -or -not (Test-Path -LiteralPath $Output)) {
            throw "Evaluation failed to produce a report. Inspect $Variant.log."
        }
        $After = @(Get-FileHash -LiteralPath $Tracked -Algorithm SHA256 | Select-Object Path,Hash)
        if (Compare-Object $Before $After -Property Path,Hash) {
            throw 'Inputs changed during evaluation. Reports are not a matched comparison.'
        }
        $Result = Get-Content -LiteralPath $Output -Raw | ConvertFrom-Json
        if ($Result.track -ne 'live') { throw 'Expected a live model report.' }
        $Correct = @($Result.results | Where-Object { $_.hidden_tests.passed }).Count
        Write-Host "$Variant completed: $($Result.fixtures_passed)/$($Result.fixtures_total); independent code checks: $Correct/$($Result.fixtures_total)"
    }
    @{matched=$true; adapter=$Candidate; token_limit=512; max_steps=12; reports=$Reports; promotion='not performed'} |
        ConvertTo-Json | Set-Content -LiteralPath (Join-Path $Reports 'comparison.json') -Encoding utf8
} finally { Pop-Location }
