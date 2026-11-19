@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 133 - a bucket of spatial partitioning families on one mesh, k-means view buckets on (direction, log distance),
rem   an onion envelope for the switch; judged per mesh category of idea 85 against each family one at a time.
rem   run_all.bat               full run: idea 85's 48 measured meshes, idea 72's panel tool (counted costs)
rem   run_all.bat --quick       smoke run: two meshes per category, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 85's full run, idea 72's panel tool (pinned) and nosp_structsel. The gate is PROPOSED 2026-11-15
rem ([ambigious] [need revision]); the owner confirms it before any run.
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
