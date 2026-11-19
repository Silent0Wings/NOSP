@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 166 - real scene harness: MEASUREMENT ONLY (owner, 2026-11-19). The baselines of a scene of many instances
rem (draw_all, obj_frustum, obj_frustum_pyr and its A/A twin) timed on S10, S40 and S160 with four camera path sets.
rem It decides nothing about a winner. No network anywhere in this idea.
rem   run_all.bat               full run (every size, path set, path and seed; estimate and shrink order applied first)
rem   run_all.bat --quick       smoke run: S10, the mix and slow sets, one seed, real timing; never a result
rem   run_all.bat --list        list the stages
rem Needs the scene files of this idea (scene_build, pinned), this idea's tool (cppuild_tool.bat, pinned in the config),
rem CUDA torch not needed, the RTX 3080 laptop on AC power.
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
