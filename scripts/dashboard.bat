@echo off
rem Thin wrapper: real script is scripts\dashboard\dashboard.bat
call "%~dp0dashboard\dashboard.bat" %*
exit /b %ERRORLEVEL%
