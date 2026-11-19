@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 153 - idea 140's tile light lists with the network evaluated ON the GPU (2026-11-18, owner request): a compute
rem shader evaluates the network for all 256 tiles from weights in a GPU buffer and writes the per-tile lists on the GPU;
rem training on the GPU; gate = the network arm's whole cost (camera upload, inference, exact test of its candidates, list
rem writes) against idea 148's binned assignment on the GPU and the plain exact pass on the GPU, per tier. A pre-check of
rem the room runs before any training. The gate is PROPOSED; the owner confirms.
rem   run_all.bat               full run: idea 140's full scene (9 merged meshes), 3 seeds, one gate row per tier
rem   run_all.bat --quick       smoke run: the quick pair, one seed, fewer views, 3 timed rounds, never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 140's finished runs (pinned), this idea's tool (cpp/build_tool.bat, pinned), CUDA torch, GL 4.3, the RTX 3080
rem laptop on AC power. A full run needs a finished quick run first (the estimate stage scales its seconds).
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
