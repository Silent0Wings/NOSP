@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 30 - kNN active labelling (plan_knn_active_labelling.md)
rem   run_all.bat               full run (pools, acquisition arms, relabel check, condensing, Model 1 arms; one gate decision)
rem   run_all.bat --quick       smoke run (40/120 pool views, 20/60 test views, 16 rays, 1 unit, budgets 10 and 30, 2 shuffles)
rem   run_all.bat --list        list the stages
rem The exit code of scripts\run_flow.py must reach the caller: `exit /b %errorlevel%`
rem inside an `if exist ( ... )` block is expanded when the block is parsed and would
rem always return 0, so the fallback uses a label instead of a block.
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
