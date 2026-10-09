@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Until scripts\run_flow.py exists this writes a NOT_IMPLEMENTED reports\verdict.json and exits 3.
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
if exist "%~dp0scripts\run_flow.py" (
    "%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
    exit /b %errorlevel%
)
"%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."
exit /b %errorlevel%
