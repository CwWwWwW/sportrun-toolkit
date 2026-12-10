@echo off
cd /d "%~dp0"
"%~dp0sportrun.exe" %*
exit /b %ERRORLEVEL%
