@echo off
setlocal
cd /d "%~dp0.."
where python >nul 2>&1
if errorlevel 1 (
  echo Python 3.10 or newer is required. Check your PATH.
  pause
  exit /b 1
)
if /I "%~1"=="--background" (
  python -m autoweb start --tray --background
) else (
  python -m autoweb start --tray
)
if errorlevel 1 (
  echo AutoWeb could not start. Check the message above.
  pause
  exit /b 1
)
