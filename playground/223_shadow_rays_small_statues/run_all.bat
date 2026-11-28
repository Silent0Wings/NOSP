@echo off
rem Idea 223 - shadow rays with the learned surface on small statues (variant of idea 216; owner picks, decision 363). Built 2026-11-28, NOT RUN.
rem   run_all.bat               full run (5 statues up to 1.1 million triangles; trains lucy_1m and thai_statue_1m on the GPU first)
rem   run_all.bat --quick       smoke run: armadillo (reused) and lucy_1m (trained, 1 seed), 6 views, few rounds, wiring only, always INCOMPLETE
rem   run_all.bat --list        list the stages
rem The tool is idea 216's (build it there, pin it in configs\small_statues.json); empty pins stop the flow INCOMPLETE.
rem The flow runs under the standard interpreter; training uses the GPU only.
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
