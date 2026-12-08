@echo off
REM ============================================================
REM  M18 - Integrity, on its own: API 8118, web 5218.
REM  The platform's start.bat runs this; the web window is only
REM  needed when the module runs alone. Setup: README.md.
REM
REM  Usage:  start_integrity.bat          launch M18
REM          start_integrity.bat -Check   verify prerequisites only
REM ============================================================

cd /d "%~dp0Backend"
if not exist ".venv\Scripts\python.exe" (
  echo [MISSING] Backend\.venv - create it as README.md says.
  exit /b 1
)
if /i "%~1"=="-Check" (
  echo [OK] M18 is ready to start.
  exit /b 0
)
if exist "%~dp0Frontend\node_modules" start "M18 web" /d "%~dp0Frontend" cmd /k npm run dev
".venv\Scripts\python.exe" -m uvicorn backend_M18_Integrity.app:app --port 8118
