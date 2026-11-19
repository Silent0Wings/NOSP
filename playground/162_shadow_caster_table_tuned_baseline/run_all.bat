@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 162 - idea 109's fixed variant: shadow casters from a table over light poses AND the light frustum, every
rem per-frame cost counted (GPU pass + CPU decision + CPU hand-off), against plain light-frustum culling, per size tier.
rem   run_all.bat               full run: idea 96's 9 merged meshes, 3 seeds, one pooled gate row per tier
rem   run_all.bat --quick       smoke run: T100k_1 only, seed 4242, a 4 x 4 table, 12 timed rounds, never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 109's finished runs (read, pinned), idea 146's full-run training labels (read, pinned), idea 162's tool
rem (cpp/build_tool.bat, pinned), the RTX 3080 laptop on
rem AC power. The room pre-check (stage 3) ends a full run INCOMPLETE before the long stages when there is under 2 % of room.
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

