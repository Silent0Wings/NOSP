@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 34 - directional scene buckets (6 face trees chosen once at scene start by Model D).
rem   run_all.bat               full run (119 train variants, S01-S10, P_L 256x3 M32, P_E 1024x3 M64, 3 seeds): LONG
rem   run_all.bat --quick       smoke run (S01 + S03 and 2 variants each, S08, 64 directions, M16, 1 seed): wiring only
rem   run_all.bat --list        list the stages
rem NOT RUN YET: implementation only. See README.md. Needs build\bin\dsb_collect.exe and dsb_bench.exe.
rem The exit code of scripts\run_flow.py must reach the caller: `exit /b %errorlevel%`
rem inside an `if exist ( ... )` block is expanded when the block is parsed and would
rem always return 0, so the fallback uses a label instead of a block.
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
