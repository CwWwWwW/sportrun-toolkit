@echo off
set ROOT=%~dp0
cd /d "%ROOT%"
set PYTHONPATH=%ROOT%src
python -m sportrun.launcher
if errorlevel 1 pause
