param([string]$Workspace = $PSScriptRoot, [switch]$NoWindow)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$WorkspacePath = (Resolve-Path -LiteralPath $Workspace).Path
$DownloadsPath = Join-Path $env:USERPROFILE 'Downloads'
$env:EDITH_WORKSPACES = if (Test-Path -LiteralPath $DownloadsPath) {
    $WorkspacePath + [IO.Path]::PathSeparator + (Resolve-Path -LiteralPath $DownloadsPath).Path
} else { $WorkspacePath }
$env:EDITH_MODEL = 'edith'
$env:EDITH_MODEL_BACKEND = 'gemma4_local'
if (-not $env:EDITH_GEMMA_DEVICE) { $env:EDITH_GEMMA_DEVICE = 'hybrid' }
if (-not $env:OMP_NUM_THREADS) { $env:OMP_NUM_THREADS = '2' }
if (-not $env:MKL_NUM_THREADS) { $env:MKL_NUM_THREADS = '2' }
$env:HF_DEACTIVATE_ASYNC_LOAD = '1'
$env:EDITH_GEMMA_BASE_PATH = Join-Path $Root 'models\base\gemma-4-E2B-it'
$env:EDITH_GEMMA_ADAPTER_PATH = Join-Path $Root 'models\adapters\edith-v0.13'
$env:EDITH_HOST = '127.0.0.1'
$env:EDITH_PORT = '8765'
$env:HF_HUB_OFFLINE = '1'
$env:EDITH_OFFLINE = 'true'
$env:EDITH_ALLOW_ALL_FOLDERS = 'true'
$Logs = Join-Path $Root 'data\hud'
New-Item -ItemType Directory -Force -Path $Logs | Out-Null
$Running = $false
try { $Health = Invoke-RestMethod 'http://127.0.0.1:8765/health'; $Running = $Health.status -eq 'ok' } catch {}
if (-not $Running) {
    $Process = Start-Process -FilePath $Python -ArgumentList '-m','edith.server' -WorkingDirectory $Root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $Logs 'server.log') -RedirectStandardError (Join-Path $Logs 'server-error.log')
    Set-Content -LiteralPath (Join-Path $Logs 'server.pid') -Value $Process.Id
    for ($Attempt = 0; $Attempt -lt 30; $Attempt++) {
        Start-Sleep -Milliseconds 500
        try { $Health = Invoke-RestMethod 'http://127.0.0.1:8765/health'; $Running = $Health.status -eq 'ok'; break } catch {}
    }
}
if (-not $Running) { throw "EDITH server did not start. Check $Logs\server-error.log" }
if (-not $NoWindow) {
    Push-Location -LiteralPath $Root
    try {
        $PairCode = & $Python -m edith.pairing
        if ($LASTEXITCODE -ne 0) { throw 'Could not create the EDITH display link.' }
    } finally { Pop-Location }
    $DisplayUrl = 'http://127.0.0.1:8765/#pair=' + $PairCode.Trim()
    $Edge = Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe'
    if (Test-Path -LiteralPath $Edge) { Start-Process -FilePath $Edge -ArgumentList ('--app=' + $DisplayUrl) }
    else { Start-Process $DisplayUrl }
}
Write-Host 'EDITH HUD: http://127.0.0.1:8765/'
Write-Host 'The launcher pairs this display automatically. No API token entry is needed.'
