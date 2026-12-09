@echo off
cd /d "%~dp0.."
"%~dp0..\sportrun.exe" run --auto >> "%~dp0..\work\sportrun_task.log" 2>&1
