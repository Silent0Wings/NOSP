@echo off
rem Idea 224 - the drift picker with a safety net (variant of ideas 217 and 221; decision 366). NOT RUN YET: the flow stops
rem INCOMPLETE until the x224 tool is built (cpp\build_tool.bat), its sha256 is pinned in configs\guarded_picker.json, and every
rem empty pin is filled.
rem   run_all.bat               full run (fresh held meshes, drift motion, the (M, K) count, the timed run)
rem   run_all.bat --quick       smoke run: 2 meshes, 64 frames, 2 paths, 3 timed rounds, one (M, K) setting, wiring only, always INCOMPLETE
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
