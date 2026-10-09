$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "[NOSP] Running Headless Microbenchmarks" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

$BenchExe = Join-Path $ProjectRoot "build\bin\nosp_benchmark.exe"

if (-not (Test-Path $BenchExe)) {
    Write-Host "[NOSP] Benchmark executable not found. Building with benchmarks enabled..." -ForegroundColor Yellow
    & "$PSScriptRoot\build.ps1" -EnableBenchmarks -Reconfigure
    if ($LASTEXITCODE -ne 0) {
        Write-Error "[NOSP] Benchmark build failed."
        exit 1
    }
}

$ResultsDir = Join-Path $ProjectRoot ".ignore\benchmark_results"
if (-not (Test-Path $ResultsDir)) {
    New-Item -ItemType Directory -Path $ResultsDir -Force | Out-Null
}

$OutputFile = Join-Path $ResultsDir "benchmark_latest.json"
Write-Host "[NOSP] Running $BenchExe..." -ForegroundColor Green
& $BenchExe --benchmark_out=$OutputFile --benchmark_out_format=json

Write-Host "`n[NOSP] Running Performance Acceptance Gate..." -ForegroundColor Green
& $BenchExe --gate --benchmark_filter=none
exit $LASTEXITCODE
