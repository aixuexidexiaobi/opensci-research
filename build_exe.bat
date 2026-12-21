@echo off
chcp 65001 >nul
setlocal EnableExtensions
cd /d "%~dp0"

echo ============================================================
echo OpenSci Research - Windows 原生构建
echo ============================================================

where py >nul 2>nul
if errorlevel 1 (
  echo [错误] 未找到 Python Launcher。请安装 Python 3.11/3.12 x64。
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  py -3.11 -m venv .venv
  if errorlevel 1 py -3.12 -m venv .venv
  if errorlevel 1 (
    echo [错误] 创建虚拟环境失败。请确认已安装 Python 3.11 或 3.12 x64。
    pause
    exit /b 1
  )
)

call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
if errorlevel 1 goto :failed
python -m pip install -r requirements.txt
if errorlevel 1 goto :failed
python -m pip install pyinstaller pytest
if errorlevel 1 goto :failed

echo.
echo [1/3] 执行自动化测试...
python -m pytest -q
if errorlevel 1 goto :failed

echo.
echo [2/3] 编译 Windows 桌面程序...
python -m PyInstaller --noconfirm --clean --windowed --onedir ^
  --name OpenSciResearch ^
  --collect-all pymupdf ^
  --hidden-import fitz ^
  --add-data "licenses;licenses" ^
  --add-data "LICENSE.txt;." ^
  --add-data "THIRD_PARTY.md;." ^
  main.py
if errorlevel 1 goto :failed

if not exist "dist\OpenSciResearch\OpenSciResearch.exe" (
  echo [错误] 未找到预期的 EXE 文件。
  goto :failed
)

echo.
echo [3/3] 检查 Inno Setup...
where ISCC.exe >nul 2>nul
if errorlevel 1 (
  echo [提示] 未检测到 ISCC.exe。免安装程序已生成：dist\OpenSciResearch\
  echo 请安装 Inno Setup 后重新运行本脚本以生成安装包。
  goto :success
)
ISCC.exe installer.iss
if errorlevel 1 goto :failed

echo.
echo [完成] 安装包位于 installer_output 目录。
goto :success

:failed
echo.
echo [失败] 构建或测试失败。请保留以上错误信息用于排查。
pause
exit /b 1

:success
echo.
echo [完成] Windows 构建流程结束。
pause
exit /b 0
