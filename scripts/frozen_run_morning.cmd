@echo off
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
cd /d "%~dp0.."
"%~dp0..\sportrun.exe" morning --watch >> "%~dp0..\work\sportrun_task.log" 2>&1
