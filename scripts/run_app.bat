@echo off
rem Thin wrapper: real script is scripts\run\run_app.bat
call "%~dp0run\run_app.bat" %*
exit /b %ERRORLEVEL%
