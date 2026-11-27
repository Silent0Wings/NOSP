@echo off
rem Idea 214 - the growth rule against never rebuilding on longer motion (400 frames, two motion kinds; no network). A measurement after idea 205.
rem   run_all.bat               full run (idea 205's 12 test meshes F1 to F4, 8 paths, 400 frames, drift and growing; the RTX 3080 laptop on AC power, Turbo)
rem   run_all.bat --quick       smoke run: 2 meshes, 64 frames, 2 paths, 3 timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Build the tool first with playground\184_refit_or_rebuild_reset\cpp\build_tool.bat (pinned in configs\longer_motion.json). No network is used.
rem Idea 205's folder is read only (its trees and groups tables are pinned); idea 205's code is not imported.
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
