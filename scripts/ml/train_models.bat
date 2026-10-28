@echo off
REM DEPRECATED: forwards to scripts\train_models.ps1 (which forwards to the
REM pipeline orchestrator) and returns its exit code; never a silent success.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0train_models.ps1" %*
exit /b %ERRORLEVEL%
