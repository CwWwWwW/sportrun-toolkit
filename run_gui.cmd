@echo off
chcp 65001 >nul
set ROOT=%~dp0
cd /d "%ROOT%"
set PYTHONPATH=%ROOT%src
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
where python >nul 2>nul
if %ERRORLEVEL%==0 (set "PY=python") else (set "PY=py -3")
%PY% -m sportrun.launcher
if errorlevel 1 pause
