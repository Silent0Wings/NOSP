@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 58 - does idea 56's proxy gain show in wall-clock traversal? Times its trees, SAH and the best constant cell.
rem   run_all.bat               full run: idea 56's 972 gate views x 3 seeds x 3 arms, 20 warm-up + 50 timed passes
rem   run_all.bat --quick       smoke run: wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs cwc_arm_timer.exe in build\bin (cmake --build build --target cwc_arm_timer) and idea 56's full run on disk.
rem The timing needs a quiet machine on AC: when the hardware preflight refuses, or the tool finds no AC power, the
rem flow ends INCOMPLETE (exit 3) at its timing stage, and a later run resumes from there. Recorded timing, load sampled:
rem   set NOSP_MEASURED_ENFORCE=1 and playground\run_measured.bat 58_classifier_wall_clock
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
