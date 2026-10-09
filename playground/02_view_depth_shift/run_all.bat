@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 02 - view-depth shift model. Steps 1-2 implemented; exits 3 (INCOMPLETE) after them.
rem   run_all.bat [--quick] [--dataset P]
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%
