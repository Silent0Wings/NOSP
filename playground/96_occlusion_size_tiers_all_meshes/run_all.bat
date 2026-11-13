@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 96 - idea 95's size tiers with every merged mesh drawn: idea 95's 9 merged meshes and trained masks, read from
rem   its finished run, drawn on the GPU without idea 89's back-face hole demotion; one pooled gate row per tier.
rem   run_all.bat               full run: 9 merged meshes, idea 92's draw, one pooled gate row per tier
rem   run_all.bat --quick       smoke run: idea 95's quick pair, one seed, 3 timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 95's finished runs (full and quick, pinned), idea 92's tool at its pin, the RTX 3080 laptop on AC power.
rem   About 30 to 60 minutes of GPU timing; no datagen or training.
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
