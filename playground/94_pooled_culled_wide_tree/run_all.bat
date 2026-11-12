@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 94 - idea 91's BVH8_CPU question decided by one pooled statistic: CPU traversal time of the kept mesh of idea 89's network arm
rem against one BVH8_CPU over the full mesh, idea 91's tool and stages, a pooled gate and A/A control.
rem   run_all.bat               full run: the 35 gated meshes of idea 89, the median of the worst-seed ratios must be below 1 with its CI, pooled A/A control
rem   run_all.bat --quick       smoke run: the cheapest gated mesh, one seed, 5 timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 89's full run (state.json, verdict.json, 09_score/scores.json and masks), idea 79's buckets.json, idea 72's panel,
rem idea 91's recorded tool (build-variants/x91), idea 93's pooled_core, and the machine on AC power.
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
