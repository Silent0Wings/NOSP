@echo off
rem Builds the NOSP installer: .ignore\package\NOSP-<version>-x64.msi (see build_installer.ps1).
rem   scripts\package\build_installer.bat [-SkipBuild] [-SkipSmoke]
setlocal
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0build_installer.ps1" %*
set "RC=%ERRORLEVEL%"
endlocal & exit /b %RC%
