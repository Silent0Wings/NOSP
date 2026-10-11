@echo off
setlocal
cd /d "%~dp0\.."

echo ===================================================
echo [NOSP] Running Headless Microbenchmarks
echo ===================================================

if not exist "build\bin\nosp_benchmark.exe" (
    echo [NOSP] Benchmark executable not found. Building with benchmarks enabled...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "& 'scripts\build.ps1' -Reconfigure"
    if errorlevel 1 (
        echo [NOSP] Benchmark build failed.
        exit /b 1
    )
)

rem Hardware preflight (.ignore\HARDWARE_ENVIRONMENT_WARNING.md): a FAIL (exit 4)
rem stops the run unless NOSP_ALLOW_PREFLIGHT_FAIL=1.
set "NOSP_PY=tools\training\.venv\Scripts\python.exe"
if not exist "%NOSP_PY%" set "NOSP_PY=python"
"%NOSP_PY%" tools\bench\preflight.py --md .ignore\benchmark_results\benchmark_latest_preflight.md
if errorlevel 5 exit /b %errorlevel%
if errorlevel 4 (
    if not "%NOSP_ALLOW_PREFLIGHT_FAIL%"=="1" (
        echo [NOSP] Hardware preflight FAILED: nothing was run. Set NOSP_ALLOW_PREFLIGHT_FAIL=1 to run anyway.
        exit /b 4
    )
    echo.>> .ignore\benchmark_results\benchmark_latest_preflight.md
    echo **Ran despite preflight FAIL ^(NOSP_ALLOW_PREFLIGHT_FAIL=1^).**>> .ignore\benchmark_results\benchmark_latest_preflight.md
) else if errorlevel 1 (
    echo [NOSP] Hardware preflight could not run.
    exit /b %errorlevel%
)

echo [NOSP] Running build\bin\nosp_benchmark.exe...
build\bin\nosp_benchmark.exe --benchmark_out=.ignore\benchmark_results\benchmark_latest.json --benchmark_out_format=json
endlocal
