@echo off
setlocal
cd /d "%~dp0"

set "PYEXE="
for /f "delims=" %%i in ('where pythonw.exe 2^>nul') do (
  if not defined PYEXE set "PYEXE=%%i"
)
if not defined PYEXE (
  for /f "delims=" %%i in ('where python.exe 2^>nul') do (
    if not defined PYEXE set "PYEXE=%%i"
  )
)
if not defined PYEXE (
  echo Python not found on PATH. Install Python 3.11+ and re-run.
  pause
  exit /b 1
)

start "" "%PYEXE%" "%~dp0main.py" --background
endlocal