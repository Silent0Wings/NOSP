@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 177 - axis-split Model 1 tested on views close to the trained ones (variant of idea 22)
rem   run_all.bat               full run on high_depth_complexity (about 2 h; waits for the owner's OK)
rem   run_all.bat --quick       smoke run (about 4 min; wiring only, never a result)
rem   run_all.bat --dataset P   reuse an existing .nospds (4000 directions x 6 distances)
rem Training runs on the GPU only: without CUDA the flow ends ERROR (exit 1), nothing is trained.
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
