# NOSP: Launch interactive application
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $ProjectRoot

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "[NOSP] Launching Neural Optimal Spatial Partitioning" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

$ExePath = Join-Path $ProjectRoot "build\bin\nosp_app.exe"

if (-not (Test-Path $ExePath)) {
    Write-Host "[NOSP] Executable not found. Running build first..." -ForegroundColor Yellow
    & "$PSScriptRoot\..\build\build.ps1"
    if ($LASTEXITCODE -ne 0) {
        Write-Error "[NOSP] Build failed. Cannot launch application."
        exit 1
    }
}

Write-Host "[NOSP] Running $ExePath..." -ForegroundColor Green
Start-Process $ExePath
