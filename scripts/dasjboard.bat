@echo off
rem Thin wrapper: real script is scripts\dashboard\dasjboard.bat
call "%~dp0dashboard\dasjboard.bat" %*
exit /b %ERRORLEVEL%
