@echo off
rem GubiAI Open - start the local server and open the browser.
cd /d "%~dp0"
set "PY="
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not defined PY if exist "runtime\python\python.exe" set "PY=runtime\python\python.exe"
if not defined PY goto :setup
if not exist "models\llm\active.txt" goto :setup
goto :run

:setup
echo GubiAI Open is not installed yet. Running setup (downloads about 2.7 GB)...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup.ps1" || goto :fail
if exist ".venv\Scripts\python.exe" (set "PY=.venv\Scripts\python.exe") else (set "PY=runtime\python\python.exe")

:run
"%PY%" -m app --open %*
goto :eof

:fail
echo Setup failed. See the messages above.
pause
