@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 218 - the sine field of idea 204 timed inside winner 183's frame (idea 179's tool with a new sine arm).
rem Gate: configs\gate.json (option A of the owner's picks, decision 345, fixed before the run). No training.
rem   run_all.bat                the full run (needs: the tool built and its sha pinned, the pins set, CUDA, RTX 3080, Turbo,
rem                              and a quick run on record whose projection did not say "loses on most statues")
rem   run_all.bat --quick        quick run: two statues, one seed, short runs; always ends INCOMPLETE; never a result
rem   run_all.bat --list         list the stages
rem   run_all.bat --quick --small   the small network set (2 x 32): trains its two quick statues on the GPU, then the quick run
rem   run_all.bat --small           the full run of the small set (needs the small set's own quick run on record)
rem The gate line above says "No training" for the default network set; only --small trains (stage train_small, CUDA only).
rem Build the tool first: cpp\build_tool.bat (into build-variants\x218). Pins: configs\source_pins.json (empty until the
rem main session fills them; the flow stops INCOMPLETE while any is empty).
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
