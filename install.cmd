@echo off
set ROOT=%~dp0
cd /d "%ROOT%"
where python >nul 2>nul
if errorlevel 1 (
  echo [!] 未找到 Python，请先安装 Python 3.10+ 并勾选 Add to PATH
  pause
  exit /b 1
)
echo [1/2] 安装依赖与命令行工具...
python -m pip install -e .
if errorlevel 1 (
  echo [!] 安装失败，请检查网络或手动运行: python -m pip install -e .
  pause
  exit /b 1
)
echo [2/2] 安装完成。
echo 以后双击 run_gui.cmd 打开图形界面；命令行可用 sportrun --help
pause
