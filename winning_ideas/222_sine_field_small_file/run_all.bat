@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 222 - the small sine field (idea 218's 2 x 32 networks) as a small-file variant of winner 183, timed in winner 183's
rem frame (idea 218's tool). Gate: configs\small_file.json (owner's pick, decision 360). NO TRAINING.
rem   run_all.bat               the full run (needs: idea 218's tool pinned, every pin in configs\pins.json set, CUDA, RTX 3080, Turbo)
rem   run_all.bat --quick       two statues (armadillo, dragon_res1), seed 1337, few views and rounds; always ends INCOMPLETE
rem   run_all.bat --list        list the stages
rem Output: playground\_output\222_sine_field_small_file\quick or full. NOT RUN YET: the flow stops INCOMPLETE while a pin is empty.
setlocal

call "%~dp0..\_shared\env.bat"

if errorlevel 1 exit /b %errorlevel%

rem Only --quick is forwarded to the integrity check (it picks the quick verdict folder).

set "MODE_ARG="

for %%A in (%*) do if /i "%%~A"=="--quick" set "MODE_ARG=--quick"

rem Integrity check first (PLAYGROUND_RULES.md rule 10), outside the flow so a flow cannot certify itself.

call "%~dp0..\check_integrity.bat" "%~dp0." --static --write-verdict %MODE_ARG%

if errorlevel 1 exit /b 1

rem `exit /b %errorlevel%` must never sit inside a ( ) block: %errorlevel% would be expanded when the block is PARSED.

if not exist "%~dp0scripts\run_flow.py" goto :stub

"%NOSP_PY%" -B "%~dp0scripts\run_flow.py" %*

exit /b %errorlevel%

:stub

"%NOSP_PY%" -B "%~dp0..\_shared\stub_verdict.py" "%~dp0."

exit /b %errorlevel%
