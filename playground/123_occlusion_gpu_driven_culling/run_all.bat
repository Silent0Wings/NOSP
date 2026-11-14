@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 123 - learned culling delegated to the GPU: idea 100's node network runs as a compute shader, a mask and draw-list
rem   pass turns its decisions into one indirect multi-draw of the kept cells of the one shared mesh; the CPU sends only the camera.
rem   run_all.bat               full run: idea 96's 9 merged meshes, the draws timed, one pooled gate row per tier
rem   run_all.bat --quick       smoke run: idea 96's quick pair, one seed, 3 timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 96's, idea 95's and idea 100's finished runs (pinned), idea 123's tool (cpp/build_tool.bat, pinned), the
rem RTX 3080 laptop on AC power. The gate is DECLARED 2026-11-13 (owner round 51 item 6), tagged [ambigious] [need revision].
rem A tool that cannot get GL 4.3 (exit 5) ends the run BLOCKED: no GL 4.3.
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

