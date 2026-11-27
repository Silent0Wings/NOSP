@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 213 - idea 212's batched shared hide-mask cache (one batched GPU call per mesh and frame) on MIXED scenes (nine meshes),
rem with the shared arm's two faults fixed (decision 324). Judged on mean frame time and the worst path (gate GATE_MEAN in
rem scripts\run_flow.py: PROPOSED, the owner confirms it before the full run).
rem   run_all.bat               the full run
rem   run_all.bat --quick       quick run: S160, two walk-through paths, one seed; ends INCOMPLETE; never a result
rem   run_all.bat --list        list the stages
rem Needs this idea's tool (cpp\build_tool.bat, pinned in configs\many_copies_timed.json), idea 209's run-2 scenes and networks
rem (read only, pinned in configs\source_pins.json), idea 166's scene files (pinned), idea 149's originals (pinned), and idea
rem 168's tables (pinned). The renderer must be the RTX 3080. Every pin of this idea's tool and of idea 209's inputs is empty
rem until the main session sets it: the flow then stops INCOMPLETE.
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
