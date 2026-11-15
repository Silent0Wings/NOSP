@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 127 - onion inference hysteresis: the last network answer is reused while the camera stays inside a validity envelope
rem   (a 16-bin anisotropic map fitted on training paths), judged on inference removed at kept fidelity, per network, in front
rem   of idea 56's classifier, idea 100's node-pruning network and idea 106's tile light-list network.
rem   run_all.bat               full run (pins, host networks, the C++ timing tool; INCOMPLETE until they are filled and built)
rem   run_all.bat --quick       smoke run: one network, one seed, two short paths; wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs the pinned host outputs of ideas 56, 100, 106 and 96 (configs/hysteresis.json), the C++ timing tool (cpp/, not written
rem yet), and the RTX 3080 laptop on AC power for timing. The gate is PROPOSED 2026-11-15 ([ambigious] [need revision]); the
rem owner confirms it by multiple choice before any run.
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
