param()
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$Exe = Join-Path $Root 'EDITH-Pet.exe'
$Built = Join-Path $PSScriptRoot 'dist\EDITH-Pet.exe'
if (-not (Test-Path -LiteralPath $Built)) { throw 'Build the EDITH Pet app first.' }
Copy-Item -LiteralPath $Built -Destination $Exe -Force
$Shell = New-Object -ComObject WScript.Shell
$Folders = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))
foreach ($Folder in $Folders) {
    $Shortcut = $Shell.CreateShortcut((Join-Path $Folder 'EDITH Pet.lnk'))
    $Shortcut.TargetPath = $Exe
    $Shortcut.WorkingDirectory = $Root
    $Shortcut.Description = 'EDITH floating desktop pet'
    $Shortcut.IconLocation = "$Root\apps\desktop\build\icon.ico,0"
    $Shortcut.Save()
}
Write-Host "Installed EDITH Pet: $Exe"
Write-Host 'Launch EDITH Pet from the Desktop or Start menu, or with .\LAUNCH-EDITH-PET.ps1'