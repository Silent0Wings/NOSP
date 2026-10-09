@echo off
rem Idea 02 - view-depth shift model. Steps 1-2 implemented; exits 3 (INCOMPLETE) after them.
rem   run_all.bat [--quick] [--dataset P]
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%
