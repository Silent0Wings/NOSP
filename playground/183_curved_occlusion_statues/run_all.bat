@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 environment missing.
rem Idea 183 - idea 179's curved occlusion field on large statues (Lucy, Happy Buddha, Armadillo, Thai Statue).
rem Step 2 (the timed flow, scripts\run_flow.py) is the default. Its gate is CONFIRMED (option A, configs\gate.yaml).
rem   run_all.bat --quick    wiring and rates only: 2 meshes, 1 seed; ends INCOMPLETE (exit 3); writes the projection
rem   run_all.bat            the full run: refused without the quick run's projection and above configs\timed.json's limit
rem Step 1 (the skip-share check, scripts\statue_skip_share.py) is a measurement aid and never a verdict.
rem Needs idea 179's tool (build-variants\x179\bin\nosp_x179_curved_field.exe), CUDA (RTX 3080), and the meshes made
rem by scripts\mesh_prep.py from the Stanford downloads (README.md). Training is CUDA only.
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
rem The flow runs in the repository's training venv (tools\training\.venv), as the other CUDA flows do.
set "FLOW_PY=%~dp0..\..\tools\training\.venv\Scripts\python.exe"
if not exist "%FLOW_PY%" (
  echo ERROR: %FLOW_PY% is missing ^(environment^)
  exit /b 2
)
if not exist "%~dp0scripts\run_flow.py" goto :stub
"%FLOW_PY%" -B "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%

:stub
"%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."
exit /b %errorlevel%
