@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 environment missing.
rem Idea 182 - GPU compute-shader tracer for our own BVH trees; the nine ray-tracing tree winners re-measured on the GPU.
rem MEASUREMENT ONLY (gate option A, owner 2026-11-25): PASS means the measurement is VALID, never that a tree is faster.
rem The tool is this idea's own build (cpp\, build-variants\x182, pinned by sha256 in configs\pins.json). No winner is
rem edited or re-run: their records are read and their trees are rebuilt by calling the engine's builders.
rem   run_all.bat               full run: winner 81's 26 meshes x 216 views, then winners 56/62, 47, 61 and 14 on the bunny
rem   run_all.bat --quick       quick run: bunny and dragon_res4, winner 75's arms, 36 views, 5 rounds; never a verdict
rem   run_all.bat --list        list the stages
rem Needs the tool built (cpp\build_tool.bat) and pinned (scripts\pins.py --write), the winners' recorded outputs (all
rem pinned), the RTX 3080 laptop on AC power and a quiet machine. Every command has a timeout and a stall check; the
rem flow applies the thermal cooldown rule (50 minutes idle after about 2 hours of GPU work, skipped below 47 C).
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
