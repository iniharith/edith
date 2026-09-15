param([switch]$NoWindow)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot
$Exe = Join-Path $Root 'apps\pet\dist\EDITH-Pet.exe'
$Electron = Join-Path $Root 'apps\desktop\node_modules\electron\dist\electron.exe'

if (Test-Path -LiteralPath $Exe) {
    Start-Process -FilePath $Exe
} elseif (Test-Path -LiteralPath $Electron) {
    Start-Process -FilePath $Electron -ArgumentList (Join-Path $Root 'apps\pet')
} else {
    throw 'Build the pet first: npm.cmd ci --prefix apps/pet ; npm.cmd run test --prefix apps/pet ; npm.cmd run build --prefix apps/pet'
}

Write-Host 'EDITH Pet started. It pairs itself on launch and reuses the running EDITH service when available.'