@echo off
rem Thin wrapper: real script is scripts\build\clean.bat
call "%~dp0build\clean.bat" %*
exit /b %ERRORLEVEL%
