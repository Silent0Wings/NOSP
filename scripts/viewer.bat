@echo off
rem NOSP Review Viewer: run, inspect and keep/omit every example (tools\viewer\README.md).
rem   scripts\viewer.bat                 http://127.0.0.1:8130, opens the browser
rem   scripts\viewer.bat --port N        another port
rem   scripts\viewer.bat --no-browser    server only (automated checks)
rem Exit codes: 0 clean shutdown, 1 port in use / startup error, 2 no Python found.
setlocal
for %%I in ("%~dp0..") do set "NOSP_ROOT=%%~fI"
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"
set "VIEWER_PY=%NOSP_ROOT%\tools\training\.venv\Scripts\python.exe"
if exist "%VIEWER_PY%" goto :run
where py >nul 2>nul
if errorlevel 1 (
    echo viewer: no Python interpreter found ^(tools\training\.venv or py -3^) 1>&2
    exit /b 2
)
py -3 "%NOSP_ROOT%\tools\viewer\server.py" %*
exit /b %errorlevel%

:run
"%VIEWER_PY%" "%NOSP_ROOT%\tools\viewer\server.py" %*
exit /b %errorlevel%
