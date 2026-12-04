@echo off
set ROOT=%~dp0..
cd /d "%ROOT%"
if not exist "%ROOT%\work" mkdir "%ROOT%\work"
set PYTHONPATH=%ROOT%\src
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
where python >nul 2>nul
if %ERRORLEVEL%==0 (set "PY=python") else (set "PY=py -3")
%PY% -m sportrun.cli morning --watch >> "%ROOT%\work\sportrun_morning_task.log" 2>&1
