@echo off
rem Playground integrity check (PLAYGROUND_RULES.md rule 10; plan_playground_integrity_check.md).
rem   check_integrity.bat                     every idea, every check
rem   check_integrity.bat 03 07 --static      named ideas, pre-run checks only (C1, C2, C4)
rem   check_integrity.bat --json              machine-readable (compare_all.py uses this)
rem Exit: 0 when no idea is BROKEN, else 1. run_all.bat calls it with --static --write-verdict
rem before every flow, so a BROKEN flow ends ERROR with the reason and never reaches a gate.
setlocal
call "%~dp0_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
"%NOSP_PY%" "%~dp0_shared\integrity.py" %*
exit /b %errorlevel%
