@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/BLOCKED, 1 ERROR, 2 env missing.
rem Idea 231 - splats behind one multi-dimensional onion cache, on winner 220 (CPU reference renderer, one thread).
rem See README.md and .ignore/implementation/plan_231_splat_single_onion_cache.md.
rem   run_all.bat --quick    wiring only: bonsai_trimmed, 256 x 256, depth 8; ends INCOMPLETE by design
rem   run_all.bat --full     the full run (--full is required on purpose)
rem   run_all.bat --list     list the stages
rem The exit code of scripts\run_flow.py must reach the caller: `exit /b %errorlevel%`.
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
rem Only --quick is forwarded to the integrity check (it picks the quick verdict folder).
set "MODE_ARG="
for %%A in (%*) do if /i "%%~A"=="--quick" set "MODE_ARG=--quick"
rem Integrity check first (PLAYGROUND_RULES.md rule 10), outside the flow. BROKEN -> verdict.json ERROR, exit 1.
call "%~dp0..\check_integrity.bat" "%~dp0." --static --write-verdict %MODE_ARG%
if errorlevel 1 exit /b 1
rem The flow runs in the repository's venv (NOSP_PY from env.bat), with -B (no bytecode writes).
rem A missing flow ends INCOMPLETE (exit 3) through the shared stub, as the launcher check expects.
if not exist "%~dp0scripts\run_flow.py" goto :stub
"%NOSP_PY%" -B "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%
:stub
"%NOSP_PY%" -B "%~dp0..\_shared\stub_verdict.py" "%~dp0."
exit /b %errorlevel%
