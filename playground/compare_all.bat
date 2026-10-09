@echo off
rem Compare every playground idea by its reports\verdict.json (PLAYGROUND_RULES.md section 6).
rem   compare_all.bat                read existing verdicts, print one table
rem   compare_all.bat --run          run every idea's run_all.bat first, then compare
rem   compare_all.bat --run --quick  same, forwarding --quick to every flow
rem Exit: 1 if any idea reports ERROR, else 0.
setlocal
call "%~dp0_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
"%NOSP_PY%" "%~dp0_shared\compare_all.py" %*
exit /b %errorlevel%
