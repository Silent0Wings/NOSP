@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 02 - view-depth shift model: dataset -> precheck -> wide_sweep -> reaudit -> train -> eval -> summary.
rem   run_all.bat               full run
rem   run_all.bat --quick       smoke run
rem   run_all.bat --dataset P   reuse an existing .nospds
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%
