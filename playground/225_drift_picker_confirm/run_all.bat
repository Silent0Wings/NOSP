@echo off
rem Idea 225 - confirmation of idea 224 (the drift picker with a safety net) on three more fresh mesh draws (decision 370). NOT RUN YET:
rem the flow stops INCOMPLETE until the three empty pins in configs\confirm.json are filled. Idea 224's tool is used as built.
rem   run_all.bat               full run (three draws of 12 fresh held meshes, drift motion, the timed run per draw)
rem   run_all.bat --quick       smoke run: ONE draw of 2 meshes, 64 frames, 2 paths, 3 timed rounds, wiring only, always INCOMPLETE
rem   run_all.bat --list        list the stages
rem Nothing is trained and nothing is picked here: idea 224's models, picker and net are read by path. Standard interpreter.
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
