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
rem Integrity check first (PLAYGROUND_RULES.md rule 10), outside the flow so a flow
rem cannot certify itself. BROKEN -> verdict.json ERROR with the reason, exit 1.
call "%~dp0..\check_integrity.bat" "%~dp0." --static --write-verdict %*
if errorlevel 1 exit /b 1
rem `exit /b %errorlevel%` must never sit inside a ( ) block: %errorlevel% would be
rem expanded when the block is PARSED and return 0 on a FAIL. Hence the goto.
if not exist "%~dp0scripts\run_flow.py" goto :stub
"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%

:stub
"%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."
exit /b %errorlevel%
