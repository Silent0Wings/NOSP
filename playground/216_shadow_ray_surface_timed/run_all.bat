@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 216 - shadow rays with winner 183's learned surface seen from the light's side, TIMED (scripts\run_flow.py).
rem   run_all.bat                the full run (NOT RUN yet; needs the tool built and pinned, and every source pin filled)
rem   run_all.bat --quick        quick run: two statues, one seed, a few views; ends INCOMPLETE; never a result
rem   run_all.bat --list         list the stages
rem Every pin left empty (configs\source_pins.json, configs\timed.json tool_sha256 and tool_source_sha256) makes the
rem flow stop INCOMPLETE. The tool is built by cpp\build_tool.bat into build-variants\x216.
setlocal

call "%~dp0..\_shared\env.bat"

if errorlevel 1 exit /b %errorlevel%

rem Only --quick is forwarded to the integrity check (it picks the quick verdict folder).

set "MODE_ARG="

for %%A in (%*) do if /i "%%~A"=="--quick" set "MODE_ARG=--quick"

rem Integrity check first (PLAYGROUND_RULES.md rule 10), outside the flow so a flow cannot certify itself.
rem BROKEN -> verdict.json ERROR with the reason, exit 1.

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
