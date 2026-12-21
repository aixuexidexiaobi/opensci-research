@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  py -3.11 -m venv .venv
  if errorlevel 1 py -3.12 -m venv .venv
  if errorlevel 1 (
    echo [错误] 请安装 Python 3.11 或 3.12 x64。
    pause
    exit /b 1
  )
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 goto :failed
python -m pip install -r requirements.txt
if errorlevel 1 goto :failed
python main.py
if errorlevel 1 goto :failed
goto :eof

:failed
echo [错误] 运行失败，请检查上方错误信息。
pause
exit /b 1
