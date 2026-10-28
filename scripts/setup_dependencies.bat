@echo off
rem Thin wrapper: real script is scripts\setup\setup_dependencies.bat
call "%~dp0setup\setup_dependencies.bat" %*
exit /b %ERRORLEVEL%
