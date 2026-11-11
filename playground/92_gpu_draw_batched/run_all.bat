@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 92 - GPU draw time of idea 79's view-culled kept meshes, N = 512 draws per timer query: the kept mesh of the network arm
rem   against the kept mesh of its back-face arm on the RTX 3080. Idea 87's flow, batched; no iGPU stage.
rem   run_all.bat               full run: every gated mesh of idea 89's full run (at least 31 of 35 must pass), 3 seeds, 20 timed rounds, A/A control
rem   run_all.bat --quick       smoke run: the cheapest gated mesh, one seed, 3 timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 89's full run (state.json, verdict.json and masks), idea 72's panel, cpp/build_tool.bat's tool, the RTX 3080 laptop on AC power.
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
