@echo off
rem GubiAI Open - start the local server and open the browser.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo GubiAI Open is not installed yet. Running setup...
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" || goto :fail
)
".venv\Scripts\python.exe" -m app --open %*
goto :eof
:fail
echo Setup failed. See the messages above.
pause
