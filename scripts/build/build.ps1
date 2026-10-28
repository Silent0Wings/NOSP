param (
    [string]$BuildType = "Release",
    [switch]$NoBenchmarks = $false,
    [switch]$Reconfigure = $false
)

$ProjectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $ProjectRoot

# build\ is a single-config Ninja tree (CMAKE_BUILD_TYPE=Release), where --config is
# ignored: refuse any other type instead of building Release under a Debug banner.
if ($BuildType -ne "Release") {
    Write-Host "[NOSP] build.ps1 builds only the Release tree build\ - '$BuildType' would be silently ignored." -ForegroundColor Red
    Write-Host "[NOSP] For a Debug build use: cmake --preset debug; cmake --build --preset debug" -ForegroundColor Red
    exit 2
}

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "[NOSP] Building Engine (Target: $BuildType)" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

$BuildDir = Join-Path $ProjectRoot "build"
$CacheFile = Join-Path $BuildDir "CMakeCache.txt"

if ($Reconfigure -or (-not (Test-Path $CacheFile))) {
    Write-Host "[NOSP] Configuring CMake project..." -ForegroundColor Yellow
    if ($NoBenchmarks) {
        cmake --preset release -DNOSP_BUILD_BENCHMARKS=OFF
    } else {
        cmake --preset release
    }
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
