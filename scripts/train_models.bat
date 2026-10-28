@echo off
rem Thin wrapper: real script is scripts\ml\train_models.bat
call "%~dp0ml\train_models.bat" %*
exit /b %ERRORLEVEL%
