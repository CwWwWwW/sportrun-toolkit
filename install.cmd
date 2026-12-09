@echo off
chcp 65001 >nul
set ROOT=%~dp0
cd /d "%ROOT%"
where python >nul 2>nul
if errorlevel 1 (
  where py >nul 2>nul
  if errorlevel 1 (
    echo [!] 未找到 Python，请安装 Python 3.10+ 并勾选 Add to PATH
    pause
    exit /b 1
  )
  set "PY=py -3"
) else (
  set "PY=python"
)
echo [1/2] 安装依赖（含 pefile/capstone 工具依赖）...
%PY% -m pip install -e ".[tools]"
if errorlevel 1 (
  echo [!] 安装失败，请检查网络或手动运行: python -m pip install -e ".[tools]"
  pause
  exit /b 1
)
echo [2/2] 安装完成。
echo 安装完成：命令行运行 sportrun --help；检测: sportrun detect；修复: sportrun repair
pause
