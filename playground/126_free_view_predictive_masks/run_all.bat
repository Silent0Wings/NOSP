@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 126 - free-view predictive cell masks with a bucket fallback: a freely moving camera (position and rotation), a small
rem   network that predicts a keep mask per cell for the motion-predicted pose, and K view buckets as an always-ready fallback.
rem   run_all.bat               full run: idea 96's 9 merged meshes, 8 free-view paths each, one pooled gate row per tier
rem   run_all.bat --quick       smoke run: idea 96's quick pair, one seed, 3 timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 96's, 95's finished runs (pinned), idea 126's tool (cpp/build_tool.bat, pinned) and the RTX 3080 laptop on AC
rem power. The mask network runs on the GPU at draw time (compute shader). A full run estimates its timing stage first with a
rem short probe of the tool on every mesh (printed per mesh; over 6 h is INCOMPLETE). The gate is declared 2026-11-15
rem (owner_decisions item 40; the A/A half-width limit is 1 %).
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

