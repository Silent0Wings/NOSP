@echo off
rem Idea 205 - the growth rule on small meshes with a 5 % quality limit (no network). A variant of idea 194.
rem   run_all.bat               full run (the fresh T100k test meshes kept, at least 4, every one in range and new; calibration on idea 184's three T100k meshes, paths 0 to 31; idea 184's six reported meshes; test paths 64 to 95; the RTX 3080 laptop on AC power, Turbo)
rem   run_all.bat --quick       smoke run: the same meshes, 3 timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Build the tool first with playground\184_refit_or_rebuild_reset\cpp\build_tool.bat (pinned in configs\growth_rule.json). No network is used. Idea 194's folder is not edited and its code is not imported.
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
