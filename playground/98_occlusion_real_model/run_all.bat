@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 98 - the occlusion mesh on one real model: idea 95's recipe and idea 96's draw on one Objaverse scan of 290k triangles.
rem   run_all.bat               full run: datagen (cached), labels, training (3 seeds), masks, idea 92's draw, one gate row
rem   run_all.bat --quick       smoke run: the same model, one seed, quick steps, 3 timed rounds, wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs the chosen model (scripts/select_model.py, pinned), the tools of ideas 75, 79 and 92 at their pins, the training
rem   venv, the RTX 3080 laptop on AC power. About 50 minutes of datagen, cached per file.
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

rem `exit /b %errorlevel%` must never sit inside a ( ) block: %errorlevel% would be

rem expanded when the block is PARSED and return 0 on a FAIL. Hence the goto.

if not exist "%~dp0scripts\run_flow.py" goto :stub

"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*

exit /b %errorlevel%



:stub

"%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."

exit /b %errorlevel%

