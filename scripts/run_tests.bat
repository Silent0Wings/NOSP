@echo off
rem Thin wrapper: scripts\run_tests.ps1 is the only real entry point (suite selection,
rem ctest lookup, MSVC environment). Args pass through, e.g.
rem   scripts\run_tests.bat -Suite headless -Jobs 8
rem Exit code is ctest's exit code (2 = setup error, before ctest ran).
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_tests.ps1" %*
exit /b %errorlevel%
