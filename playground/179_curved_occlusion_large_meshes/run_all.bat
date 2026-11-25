@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 179: curved occlusion field on large meshes (a variant of idea 27). An atlas of per-view curved fits, trained on
rem the GPU, scored by one GPU compute pass per rescoring, judged on whole frame time.
rem The gate (option A, CONFIRMED by the owner 2026-11-24, configs\gate.yaml): PASS when arm field is faster than the
rem whole-mesh draw on at least 8 of the 12 large meshes (worst of 3 seeds, median and upper end below 1). Winner 145's
rem table is reported on the 9 tier meshes, not gated. bunny and dragon_res4 are reported only. Holes are reported only.
rem   run_all.bat --quick       quick run: dragon_res3 and T100k_1, one seed; ends INCOMPLETE; never a result (10 to 15 min)
rem   run_all.bat               the full run (needs the quick run's measured rates first; refused above 180 minutes)
rem   run_all.bat --list        list the stages
rem Needs this idea's tool (cpp\build_tool.bat, pinned in configs\pins.json), CUDA for the training (a CPU device is an
rem error), idea 95's meshes, idea 101's records and idea 132's answer tables (all pinned). Renderer: the RTX 3080.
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
