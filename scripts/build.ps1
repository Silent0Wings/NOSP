param (
    [string]$BuildType = "Release",
    [switch]$EnableBenchmarks = $false,
    [switch]$Reconfigure = $false
)

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "[NOSP] Building Engine (Target: $BuildType)" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

$BuildDir = Join-Path $ProjectRoot "build"
$CacheFile = Join-Path $BuildDir "CMakeCache.txt"

if ($Reconfigure -or (-not (Test-Path $CacheFile))) {
    Write-Host "[NOSP] Configuring CMake project..." -ForegroundColor Yellow
    $benchFlag = if ($EnableBenchmarks) { "-DNOSP_BUILD_BENCHMARKS=ON" } else { "-DNOSP_BUILD_BENCHMARKS=OFF" }
    cmake -B build -S . -DCMAKE_BUILD_TYPE=$BuildType $benchFlag
    if ($LASTEXITCODE -ne 0) {
        Write-Error "[NOSP] CMake configuration failed."
        exit 1
    }
}

Write-Host "[NOSP] Compiling targets..." -ForegroundColor Yellow
cmake --build build --config $BuildType
if ($LASTEXITCODE -ne 0) {
    Write-Error "[NOSP] Compilation failed."
    exit 1
}

Write-Host "[NOSP] Build succeeded. Binary: build\bin\nosp_app.exe" -ForegroundColor Green
