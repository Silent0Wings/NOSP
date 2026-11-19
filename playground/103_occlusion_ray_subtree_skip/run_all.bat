@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 103 - ray tracing that skips the BVH subtrees the camera's rays will miss (idea 100's network, idea 96's meshes).
rem   run_all.bat               full run: idea 96's 9 merged meshes, the walk timed per view, one pooled gate row per tier
rem   run_all.bat --quick       smoke run: idea 96's quick pair, one seed, 3 timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem PLANNED, implementation only; gate proposed, not confirmed; not built, not run.
rem Needs idea 96's and idea 95's finished runs (pinned), idea 103's tool (cpp/build_tool.bat, pinned), idea 100's tool
rem (pinned, for the labels) and the RTX 3080 box on AC power.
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

