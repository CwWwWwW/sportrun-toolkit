@echo off
set ROOT=%~dp0..
cd /d "%ROOT%"
set PYTHONPATH=%ROOT%\src
"E:\python\python.exe" -m sportrun.cli run --auto --campus shangchuan --pace 6:00 --km 1.52 >> "%ROOT%\work\sportrun_task.log" 2>&1
