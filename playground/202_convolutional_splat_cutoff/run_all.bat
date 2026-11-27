@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/BLOCKED, 1 ERROR, 2 env missing.
rem Idea 202 - convolutional head for the splat depth cutoff (a measurement on idea 185's output; the head is trained
rem on the CUDA GPU only). See README.md.
rem   run_all.bat --quick    smoke run: two margins, the convolutional head and the pose table, on idea 33's quick
rem                          dataset: wiring only, never a result
rem   run_all.bat --full     full run: every arm at every margin on idea 33's full dataset (--full is required on purpose)
rem   run_all.bat --list     list the stages
rem The exit code of scripts\run_flow.py must reach the caller: `exit /b %errorlevel%`
rem inside an `if exist ( ... )` block is expanded when the block is parsed and would
rem always return 0, so the fallback uses a label instead of a block.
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
rem The flow runs in the repository's training venv (NOSP_PY from env.bat), with -B (no bytecode writes).
if not exist "%~dp0scripts\run_flow.py" goto :stub
"%NOSP_PY%" -B "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%

:stub
"%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."
exit /b %errorlevel%
