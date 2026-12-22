@echo off
setlocal EnableExtensions
cd /d "%~dp0"
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
  py -3.12 -m venv .venv
  if errorlevel 1 exit /b 1
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -m pip install -r requirements-web.txt -r requirements.txt pytest pyinstaller==6.22.3
if errorlevel 1 exit /b 1
call npm.cmd --prefix web install --ignore-scripts --no-fund --no-audit
if errorlevel 1 exit /b 1
"%PY%" build_windows.py
exit /b %errorlevel%
