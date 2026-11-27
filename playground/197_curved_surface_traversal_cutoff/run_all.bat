@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 197 - the count: how many box and triangle tests per ray a per-tile depth limit from winner 183's curved occlusion
rem surface removes (scripts\run_flow.py, untimed, CPU only, no network is trained).
rem   run_all.bat               the full run
rem   run_all.bat --quick       quick run: one mesh, one seed, a small grid; ends INCOMPLETE; never a result
rem   run_all.bat --list        list the stages
rem Needs this idea's tool (cpp\build_tool.bat, pinned in configs\count.json), idea 183's held views, held units and
rem field models (read only, pinned in configs\source_pins.json), and the five meshes (pinned). Every pin left empty by
rem the main session makes the flow stop INCOMPLETE.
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
