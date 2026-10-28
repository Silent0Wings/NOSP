@echo off
rem Thin wrapper: real script is scripts\run\run_benchmarks.bat
call "%~dp0run\run_benchmarks.bat" %*
exit /b %ERRORLEVEL%
