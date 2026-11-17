@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 140 - idea 106's learned tile light lists with the inference counted (2026-11-16, owner request): idea 106's gate
rem (copied word for word, the owner's to confirm) and, beside it, the counted ratio (view inputs + inference or table
rem lookup + fallback + learned build) / (exact build) for idea 106's networks in ONNX Runtime (FP32, FP16, INT8), a
rem direction x distance keep-mask table, and a small native MLP. Implementation only; not built, pinned or run.
rem   run_all.bat               full run: idea 106's full run (9 merged meshes, 3 seeds), one gate row per tier
rem   run_all.bat --quick       smoke run: idea 106's quick run, one seed, a few timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 106's finished runs (pinned), this idea's tool (cpp/build_tool.bat, pinned), and the RTX 3080 laptop on AC power.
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
