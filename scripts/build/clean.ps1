$ProjectRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $ProjectRoot

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "[NOSP] Cleaning Build Artifacts" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

$BuildDir = Join-Path $ProjectRoot "build"
if (Test-Path $BuildDir) {
    Write-Host "[NOSP] Removing $BuildDir..." -ForegroundColor Yellow
    Remove-Item -Path $BuildDir -Recurse -Force
}

Get-ChildItem -Path $ProjectRoot -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

Write-Host "[NOSP] Clean complete." -ForegroundColor Green
