@echo off
set ROOT=%~dp0..
cd /d "%ROOT%"
set PYTHONPATH=%ROOT%\src
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
"E:\python\python.exe" -m sportrun.cli morning --watch >> "%ROOT%\work\sportrun_morning_task.log" 2>&1
