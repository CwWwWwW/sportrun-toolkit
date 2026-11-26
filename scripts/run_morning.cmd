@echo off
set ROOT=%~dp0..
cd /d "%ROOT%"
set PYTHONPATH=%ROOT%\src
"E:\python\python.exe" -m sportrun.cli morning --watch >> "%ROOT%\work\sportrun_morning_task.log" 2>&1
