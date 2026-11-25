@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 environment missing.
rem Idea 191 - winner 81 re-timed in Turbo: winner 81's frozen timing sweep, timed again with the laptop in Turbo mode.
rem Needs the laptop in Turbo on AC power, a quiet machine, winner 81's frozen output
rem (winning_ideas\_output\81_root_bvh_time_wider\full, checked against its MANIFEST.sha256), idea 80's tool
rem (build-variants\x80) and configs\commands_from_81.json (made once by scripts\make_commands.py).
rem   run_all.bat --quick    wiring and rates only: 2 meshes, 5 timed rounds; ends INCOMPLETE (exit 3); writes the projection
rem   run_all.bat            the full re-time: refused without the quick run's projection and above configs\retime.json's limit
rem Only the power mode differs from winner 81's run: the gate is 81's GateSpec, read from its run_flow.py, unchanged.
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
rem The flow runs in the repository's training venv, as the other flows do; it trains nothing.
rem env.bat sets NOSP_PY to that interpreter and exits 2 when it is missing.
if not exist "%~dp0scripts\run_flow.py" goto :stub
"%NOSP_PY%" -B "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%

:stub
"%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."
exit /b %errorlevel%
