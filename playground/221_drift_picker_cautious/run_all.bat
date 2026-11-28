@echo off
rem Idea 221 - the cautious drift picker (variant of idea 217; owner picks, decision 358). NOT RUN YET: the flow stops
rem INCOMPLETE until the tool is built, its sha256 is pinned in configs\cautious_picker.json, and every empty pin is filled.
rem   run_all.bat               full run (fresh held meshes, drift motion, the timed run)
rem   run_all.bat --quick       smoke run: 2 meshes, 64 frames, 2 paths, 3 timed rounds, wiring only, always INCOMPLETE
rem   run_all.bat --list        list the stages
rem Nothing is trained here: idea 217's models are read by path. The flow runs under the standard interpreter.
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
