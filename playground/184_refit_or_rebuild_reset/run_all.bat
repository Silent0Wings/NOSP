@echo off
rem Idea 184 - refit or rebuild with features that reset on rebuild (retry of loser 118).
rem   run_all.bat               full run (idea 96's 9 merged meshes, 16 held-out paths, the RTX 3080 laptop on AC power, Turbo)
rem   run_all.bat --quick       smoke run: one mesh pair, one seed, 3 timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Build the tool first with cpp\build_tool.bat (pinned in configs\refit_reset.json). Training is on the GPU only.
setlocal

call "%~dp0..\_shared\env.bat"

if errorlevel 1 exit /b %errorlevel%

set "MODE_ARG="

for %%A in (%*) do if /i "%%~A"=="--quick" set "MODE_ARG=--quick"

rem Integrity check first (PLAYGROUND_RULES.md rule 10), outside the flow so a flow cannot certify itself.

call "%~dp0..\check_integrity.bat" "%~dp0." --static --write-verdict %MODE_ARG%

if errorlevel 1 exit /b 1

if not exist "%~dp0scripts\run_flow.py" goto :stub

"%NOSP_PY%" -B "%~dp0scripts\run_flow.py" %*

exit /b %errorlevel%

:stub

"%NOSP_PY%" -B "%~dp0..\_shared\stub_verdict.py" "%~dp0."

exit /b %errorlevel%
