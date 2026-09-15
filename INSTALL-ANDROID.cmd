@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0CONNECT-EDITH-ANDROID.ps1" -Install
if errorlevel 1 (
  echo Installation or pairing failed. Read the message above.
) else (
  echo EDITH installed and paired. Keep the USB cable connected.
)
pause
