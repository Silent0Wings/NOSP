@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 155 - idea 122's pooled mask alone (no network at run time) vs the whole mesh (hardware back-face culling).
rem   run_all.bat               full run: idea 96's 9 merged meshes, one pooled gate row per tier (needs a quick run first:
rem                             the estimate stage scales from it)
rem   run_all.bat --quick       smoke run: idea 96's quick pair, one seed, 3 timed rounds, never a verdict
rem   run_all.bat --list        list the stages
rem Needs ideas 96, 95 and 136 finished runs (pinned), idea 155's tool (cpp/build_tool.bat, pinned), CUDA torch for the
rem pool stage, the RTX 3080 laptop on AC power. The gate is DECLARED by the owner 2026-11-18 (owner_decisions item 138).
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

