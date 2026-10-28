@echo off
rem Thin wrapper: real script is scripts\build\build.bat
call "%~dp0build\build.bat" %*
exit /b %ERRORLEVEL%
