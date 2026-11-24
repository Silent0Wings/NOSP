@echo off
rem NOSP: installs the training dependencies (Python 3.9.13 and the pinned packages, torch 2.8.0+cu126) for this
rem user into %LOCALAPPDATA%\NOSP\python. No admin rights; about 3 GB download, 10-20 min. NOSP starts this from
rem Interactive > "Install training dependencies"; it can also be run by hand.
rem   install_training_deps.bat [--dry-run] [--remove] [--root DIR] [--no-pause]
rem The work is done by install_training_deps.ps1 next to this file (Windows PowerShell 5.1, ships with Windows).
setlocal
set "NOSP_PAUSE=1"
for %%a in (%*) do if /i "%%~a"=="--no-pause" set "NOSP_PAUSE=0"
for %%a in (%*) do if /i "%%~a"=="--dry-run" set "NOSP_PAUSE=0"
title NOSP - training dependencies
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_training_deps.ps1" %*
set "RC=%ERRORLEVEL%"
echo.
if "%RC%"=="0" (echo [NOSP] Finished. You can close this window.) else (echo [NOSP] Failed with code %RC%. The log is in %LOCALAPPDATA%\NOSP\python\install.log)
if "%NOSP_PAUSE%"=="1" pause
endlocal & exit /b %RC%
