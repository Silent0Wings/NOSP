@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 12 - partitioner gradient, variant C (screen tile x view-depth slice), Gate 1 rows.
rem   run_all.bat               full run (whole-view baseline + 12 configurations)
rem   run_all.bat --quick       smoke run (2 levels x 16 directions x 16^2 rays)
rem   run_all.bat --list        list the stages
rem The exit code of scripts\run_flow.py must reach the caller: `exit /b %errorlevel%`
rem inside an `if exist ( ... )` block is expanded when the block is parsed and would
rem always return 0, so the fallback uses a label instead of a block.
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
if not exist "%~dp0scripts\run_flow.py" goto :stub_verdict
"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%

:stub_verdict
rem No flow yet: write a NOT_IMPLEMENTED verdict (exits 3).
"%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."
exit /b %errorlevel%
