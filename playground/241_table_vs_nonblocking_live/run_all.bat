@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 241 - idea 240 with live culling that never waits for a query (owner 2026-12-01). Tool: cpp\build_tool.bat.
rem The lines below are idea 240's: the same paths, frames and timing settings.
rem   run_all.bat               full run, no flag: three meshes, two paths of 108 frames each, idea 145's timing settings
rem   run_all.bat --quick       smoke run: one mesh, one path, 12 frames, 3 timed rounds, never a verdict (INCOMPLETE)
rem   run_all.bat --list        list the stages
rem Needs idea 145's full run, idea 132's table and idea 100's host state (pinned), idea 145's tool (cpp/build_tool.bat,
rem pinned), the RTX 3080 laptop on AC power.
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
