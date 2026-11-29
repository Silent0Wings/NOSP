@echo off
rem Idea 226 - the drift picker that keeps the old subtree when a rebuild comes out worse (decision 373). NOT RUN YET: build the tool first
rem (cpp\build_tool.bat, then cpp's self-check) and fill the empty pins in configs\keep_better.json; until then the flow stops INCOMPLETE.
rem   run_all.bat               full run (three draws of 12 fresh held meshes, drift motion, 14 timed arms per draw)
rem   run_all.bat --quick       smoke run: ONE draw of 2 meshes, 64 frames, 2 paths, 3 timed rounds, wiring only, always INCOMPLETE
rem   run_all.bat --list        list the stages
rem Nothing is trained and nothing is picked here: idea 217's models are read by path. Standard interpreter.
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
