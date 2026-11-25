@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 environment missing.
rem Idea 186 - clean Gate 0 retry of idea 34 (owner's choice 2026-11-25: 34's gate unchanged, arm G gated).
rem   run_all.bat --quick          S01 + S03 with 64 directions: wiring only; ends INCOMPLETE (exit 3)
rem   run_all.bat                  the full run (about 65 minutes; counted work, no timing window needed)
rem   run_all.bat --describe-gate  declarations only, nothing runs
setlocal

call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%

rem Only --quick is forwarded to the integrity check (it picks the quick verdict folder).
set "MODE_ARG="
for %%A in (%*) do if /i "%%~A"=="--quick" set "MODE_ARG=--quick"

rem Integrity check first (PLAYGROUND_RULES.md rule 10), outside the flow so a flow cannot certify itself.
call "%~dp0..\check_integrity.bat" "%~dp0." --static --write-verdict %MODE_ARG%
if errorlevel 1 exit /b 1

rem `exit /b %errorlevel%` must never sit inside a ( ) block: hence the goto.
if not exist "%~dp0scripts\run_flow.py" goto :stub
"%NOSP_PY%" -B "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%

:stub
"%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."
exit /b %errorlevel%
