@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-graph.ps1" %*
exit /b %errorlevel%
