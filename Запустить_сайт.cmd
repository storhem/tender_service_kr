@echo off
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run-local.ps1"
if errorlevel 1 (
  echo Website startup failed. See the messages above and the .local logs.
) else (
  echo Open http://127.0.0.1:5173 in your browser.
)
pause
