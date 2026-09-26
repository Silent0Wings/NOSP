@echo off
setlocal
cd /d "%~dp0\.."

echo ===================================================
echo [NOSP] Running Headless Microbenchmarks
echo ===================================================

if not exist "build\nosp_benchmark.exe" (
    echo [NOSP] Benchmark executable not found. Building with benchmarks enabled...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "& 'scripts\build.ps1' -EnableBenchmarks -Reconfigure"
    if errorlevel 1 (
        echo [NOSP] Benchmark build failed.
        exit /b 1
    )
)

echo [NOSP] Running build\nosp_benchmark.exe...
build\nosp_benchmark.exe --benchmark_out=.ignore\benchmark_results\benchmark_latest.json --benchmark_out_format=json
endlocal
