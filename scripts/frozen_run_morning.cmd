@echo off
cd /d "%~dp0.."
"%~dp0..\sportrun.exe" morning --watch >> "%~dp0..\work\sportrun_task.log" 2>&1
