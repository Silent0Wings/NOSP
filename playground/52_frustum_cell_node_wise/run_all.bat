@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 52 - frustum cell node-wise (each frustum cell chooses its own split depth, on idea 09's recursion).
rem   run_all.bat               full run (240 views, 24 configurations, 3 seeds if the pre-check clears)
rem   run_all.bat --quick       smoke run: wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs build\bin\fcn_cell_depth_sweep.exe (cmake --build build --target fcn_cell_depth_sweep) and x39_adaptive_tree.exe.
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
rem Only --quick is forwarded to the integrity check (it picks the quick verdict folder).
set "MODE_ARG="
for %%A in (%*) do if /i "%%~A"=="--quick" set "MODE_ARG=--quick"
rem Integrity check first (PLAYGROUND_RULES.md rule 10), outside the flow so a flow
rem cannot certify itself. BROKEN -> verdict.json ERROR with the reason, exit 1.
call "%~dp0..\check_integrity.bat" "%~dp0." --static --write-verdict %MODE_ARG%
if errorlevel 1 exit /b 1
rem `exit /b %errorlevel%` must never sit inside a ( ) block: %errorlevel% would be
rem expanded when the block is PARSED and return 0 on a FAIL. Hence the goto.
if not exist "%~dp0scripts\run_flow.py" goto :stub
"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%

:stub
"%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."
exit /b %errorlevel%
