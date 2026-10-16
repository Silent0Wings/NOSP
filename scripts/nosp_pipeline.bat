@echo off
REM nosp_pipeline.bat -- forwards every argument to scripts\nosp_pipeline.ps1 and
REM returns its exit code (0 PASS, 4 gate FAIL, 3 INCOMPLETE, 1 ERROR, 2 environment).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0nosp_pipeline.ps1" %*
exit /b %ERRORLEVEL%
