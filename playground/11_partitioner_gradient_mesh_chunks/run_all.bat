@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem
rem NOTE the flat structure. Branching on the flow's exit code from INSIDE an
rem `if exist (...)` block reads `%errorlevel%` at PARSE time -- i.e. the value
rem from before the flow ran -- so the block form always `exit /b 0` and reports
rem PASS for a flow that decided FAIL or INCOMPLETE. That is a direct violation
rem of PLAYGROUND_RULES rule 2 ("never exit 0 just because the flow ran to the
rem end"). Ideas 01-06 use this flat form; 07-17 carried the broken nested one.
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
if not exist "%~dp0scripts\run_flow.py" (
    "%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."
    exit /b 3
)
"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%
