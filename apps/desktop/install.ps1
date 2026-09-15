param()
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..')).Path
$Exe = Join-Path $Root 'EDITH.exe'
$Built = Join-Path $PSScriptRoot 'dist\EDITH.exe'
if (-not (Test-Path -LiteralPath $Built)) { throw 'Build the EDITH Windows app first.' }
Copy-Item -LiteralPath $Built -Destination $Exe -Force
$Shell = New-Object -ComObject WScript.Shell
$Folders = @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))
foreach ($Folder in $Folders) {
    $Shortcut = $Shell.CreateShortcut((Join-Path $Folder 'EDITH.lnk'))
    $Shortcut.TargetPath = $Exe
    $Shortcut.WorkingDirectory = $Root
    $Shortcut.Description = 'EDITH local assistant'
    $Shortcut.IconLocation = "$Root\apps\desktop\build\icon.ico,0"
    $Shortcut.Save()
}
Write-Host "Installed EDITH: $Exe"
Write-Host 'Open EDITH from the Desktop or Start menu.'
