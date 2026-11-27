@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 211 - idea 209's shared hide-mask cache with the network answers batched into one GPU dispatch per frame.
rem   run_all.bat               the full run (the gate is PROPOSED in scripts\run_flow.py until the owner confirms it)
rem   run_all.bat --quick       quick run: S160, two walk-through paths, one seed; ends INCOMPLETE; never a result
rem   run_all.bat --list        list the stages
rem Needs this idea's tool (cpp\build_tool.bat, pinned in configs\many_copies_timed.json), idea 209's run-2 outputs (read only,
rem pinned in scripts\run_flow.py), idea 166's scene files (pinned), idea 149's originals (pinned), and idea 168's tables (pinned).
rem The renderer must be the RTX 3080. Every pin of this idea's tool and of idea 209's files is empty until the main session
rem sets it: the flow then stops INCOMPLETE.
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
