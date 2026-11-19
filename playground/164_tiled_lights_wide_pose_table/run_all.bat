@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 164 - idea 148's tile light lists with a wide pose table (2026-11-18, owner's order after the pre-check of 148's
rem table). Part A: the binned build (boundary planes, column and row bit sets) is the gated baseline. Part B: a camera-pose
rem table, cap lifted and pole cells built (method, layout wide), with 16 x 4 x 4 and idea 148's narrow layout reported.
rem Every arm runs the same per-tile light loop after its lists. NO network anywhere in this idea.
rem   run_all.bat               full run: idea 140's scene (9 merged meshes, 3 seeds); refused unless quick/estimate.json says <= 3 h
rem   run_all.bat --quick       smoke run: one real tier mesh (T100k_1), one seed, real layouts; writes the full-run estimate
rem   run_all.bat --list        list the stages
rem Needs idea 140's finished run (scene only, pinned), idea 148's finished full run (its seconds, the estimate only, pinned),
rem this idea's tool (cpp/build_tool.bat, pinned), the RTX 3080 on AC power.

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
