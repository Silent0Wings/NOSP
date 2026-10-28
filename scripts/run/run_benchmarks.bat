@echo off
rem Thin wrapper: scripts\run\run_benchmarks.ps1 is the only real entry point (hardware
rem preflight, load sampling during the run, gate). Exit codes pass through:
rem 0 ok, 4 preflight FAIL (nothing run), 6 measured under foreign load, 3 gate
rem INCOMPLETE, 1 error. If a caller loses the code (cmd /c without call), the
rem marker files .ignore\benchmark_results\benchmark_latest_run.PREFLIGHT_FAILED /
rem .LOAD_INVALID still say what happened.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run_benchmarks.ps1" %*
exit /b %errorlevel%
