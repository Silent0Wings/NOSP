@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 158 - onion low-latency inference on the GPU (winner 125's live cache rule on the GPU, idea 131's anchors and
rem envelopes, a draw of the kept cells, the whole frame timed). Plan: .ignore/implementation/plan_onion_low_latency_gpu.md.
rem   run_all.bat               full run (needs a completed quick run first: the estimate is scaled from it)
rem   run_all.bat --quick       T100k_1 only, one seed, 5 warm-up and 20 rounds; no verdict (a wiring check)
rem   run_all.bat --list        list the stages
rem Needs winner 125's full run (read only), idea 131's files (read only), idea 136's state (pinned), the tool built by
rem cpp/build_tool.bat (pinned in the config), the RTX 3080 laptop on AC power.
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
