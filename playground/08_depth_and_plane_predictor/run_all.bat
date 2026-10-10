@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 08 - depth-and-plane-predictor (Model 3): datagen -> audit (G1) -> train -> export -> eval -> summary.
rem   run_all.bat               full run
rem   run_all.bat --quick       smoke run
rem   run_all.bat --dataset P   reuse an existing .nospdp
rem
rem NOTE ON THE STRUCTURE BELOW: `exit /b %errorlevel%` must NOT sit inside a
rem parenthesised block. `%errorlevel%` in a block is expanded when the block is
rem PARSED, so it would carry the exit code of whatever ran BEFORE the flow --
rem making this launcher report 0 on a FAIL, which rule 2 forbids outright
rem ("never exit 0 just because the flow ran to the end"). `goto` labels keep the
rem expansion at execution time, which is why the stub branch is a label and not
rem an `if exist (...)` block.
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
