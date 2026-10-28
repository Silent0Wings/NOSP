@echo off
setlocal
cd /d "%~dp0\..\.."

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0\setup_dependencies.ps1"
endlocal
