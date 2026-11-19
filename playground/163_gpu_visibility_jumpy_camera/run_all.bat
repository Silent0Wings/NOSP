@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 163 - GPU visibility with a jumpy camera: MEASUREMENT ONLY, no pass or fail (owner, 2026-11-18, owner_decisions
rem items 138 and 139). Idea 149's cached variants (V2 onion cache, V3 cell table) against the whole-mesh draw and the
rem live culls, as the camera turns faster and jumps. The tool is a copy of idea 149's tool with one added option.
rem   run_all.bat               full run: idea 96's 9 merged meshes, every held-out far cap view, 6 jump settings
rem   run_all.bat --quick       smoke run: one mesh (T100k_1), 6 views, two settings, real timing; never a result
rem   run_all.bat --list        list the stages
rem Needs idea 101's finished full run and idea 149's full run (both pinned), this idea's tool (cpp/build_tool.bat, pinned),
rem idea 149's pinned tool (build-variants\x149), CUDA torch, the RTX 3080 laptop on AC power.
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
