@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 132 - the bucket answer table: idea 73's direction x distance-band keying as an answer cache in front of the networks of
rem   ideas 56, 100 and 106. Each bucket stores one answer fitted on its training views; a lookup serves it, no network runs.
rem   run_all.bat               full run: every network mesh's cost table (idea 56: 3, ideas 100 and 106: 9 each)
rem   run_all.bat --quick       smoke run: one table, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Built and unrun (2026-11-16: the timing inputs, the mask lookup and the mask CI are coded; reworked the same day: idea 136's networks,
rem   the per-frame path with misses and fallback, native inference); a run ends INCOMPLETE (exit 3) until the tool is built and pinned. The gate is PROPOSED
rem ([ambigious] [need revision]); the owner confirms it before any run.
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

"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*

exit /b %errorlevel%
