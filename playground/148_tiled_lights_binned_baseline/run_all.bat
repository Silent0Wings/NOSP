@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 148 - idea 140's tile light lists against a strong baseline (2026-11-17, owner request). Part A: the binned
rem build (boundary planes, column and row bit sets) and a pre-check of the room left over it (brute force, binned, oracle).
rem Part B: a camera-pose table of conservative per-tile lists, a miss falls back to the binned build; gate = the table
rem arm's whole cost (key, lists, miss path, upload) against the binned build's, per tier, with no missed pair.
rem   run_all.bat               full run: idea 140's full run (9 merged meshes, 3 seeds), one gate row per tier
rem   run_all.bat --quick       smoke run: idea 140's quick run, one seed, a small table, 3 timed rounds, never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 140's finished runs (pinned), this idea's tool (cpp/build_tool.bat, pinned), the RTX 3080 laptop on AC power.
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
