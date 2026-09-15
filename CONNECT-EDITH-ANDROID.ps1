param([string]$Serial = '', [switch]$Install)
$ErrorActionPreference = 'Stop'
$Adb = Join-Path $env:LOCALAPPDATA 'Android\Sdk\platform-tools\adb.exe'
if (-not (Test-Path -LiteralPath $Adb)) { throw 'Android platform-tools adb.exe was not found.' }
$DeviceArgs = @()
if ($Serial) { $DeviceArgs = @('-s', $Serial) }
& $Adb @DeviceArgs reverse tcp:8765 tcp:8765
if ($LASTEXITCODE -ne 0) { throw 'Connect and authorize one Android phone for USB debugging, or specify -Serial.' }
if ($Install) {
    $Apk = Join-Path $PSScriptRoot 'apps\android\app\build\outputs\apk\debug\app-debug.apk'
    if (-not (Test-Path -LiteralPath $Apk)) { throw 'Build the Android APK first.' }
    & $Adb @DeviceArgs install -r $Apk
    if ($LASTEXITCODE -ne 0) { throw 'Android installation failed.' }
}
$Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& (Join-Path $PSScriptRoot 'LAUNCH-EDITH-HUD.ps1') -NoWindow | Out-Null
Push-Location -LiteralPath $PSScriptRoot
try {
    $PairCode = & $Python -m edith.pairing
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the phone pairing link.' }
} finally { Pop-Location }
& $Adb @DeviceArgs shell am start -n local.edith.hud/.MainActivity --es pair_code $PairCode.Trim() | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not open EDITH on the phone.' }
Write-Host 'EDITH is ready on your phone. Keep the USB connection active while using it.'
