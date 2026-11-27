@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 204 - step 1, the count: a small sine-activated network per mesh against winner 183's atlas at equal wrongly
rem hidden pixels (gate in scripts\run_flow.py and configs\sine.json, fixed before the run). CUDA only; no frame timed.
rem   run_all.bat               the full run
rem   run_all.bat --quick       quick run: one statue, seed 1337, the 2 x 32 size, few epochs; ends INCOMPLETE; never a result
rem   run_all.bat --list        list the stages
rem Needs winner 183's full record (read only, pinned in configs\source_pins.json: views, labels, atlas models, equal-quality
rem records) and idea 179's modules (called unchanged). The pins are empty until the main session sets them: the flow then
rem stops INCOMPLETE.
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
