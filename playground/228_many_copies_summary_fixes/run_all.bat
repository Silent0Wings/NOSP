@echo off
rem Idea 228 - an untimed re-score of idea 209's recorded raw rows: the per-path win counts (its live line prints 0) and the tables
rem arm's hole count where the recorded rows hold it. NOT RUN YET: fill the empty pins in configs\summary_fixes.json first; until
rem then the flow stops INCOMPLETE.
rem   run_all.bat               full run (2 scene sizes, 27 paths, 3 seed models; reads recorded files only, a few minutes)
rem   run_all.bat --quick       smoke run: the first 2 paths of scene size S160, wiring only, always INCOMPLETE
rem   run_all.bat --list        list the stages
rem Nothing is timed, trained, picked or re-run here: idea 209's timing and holes files are read by path.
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
