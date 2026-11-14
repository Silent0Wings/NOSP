@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 106 - a learned light list per screen tile from the camera position: the CPU light-list build of a small network
rem against the exact per-tile frustum test, per size tier on idea 96's 9 merged meshes, each mesh with its own lights,
rem views and networks. REDESIGNED 2026-11-13: the gate is tagged [ambigious] [need revision] (plan_tiled_light_lists.md
rem section 2), implementation only, and the tool is not built or pinned.
rem   run_all.bat               full run: idea 96's 9 merged meshes, one pooled gate row per tier
rem   run_all.bat --quick       smoke run: idea 96's quick pair, one seed, a few timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 96's finished runs (pinned), this idea's tool (cpp/build_tool.bat, pinned), and the RTX 3080 laptop on AC power.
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
