@echo off
cd /d "%~dp0"
if not exist "web\dist\index.html" (
  echo Build web first. See WEB_0.4.md
  pause
  exit /b 1
)
".venv\Scripts\python.exe" web_main.py %*
if errorlevel 1 pause
