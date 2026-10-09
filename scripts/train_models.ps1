$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

Write-Host "===================================================" -ForegroundColor Cyan
Write-Host "[NOSP] Training Neural Slicing Models (PyTorch -> ONNX)" -ForegroundColor Cyan
Write-Host "===================================================" -ForegroundColor Cyan

$Python = Get-Command "python" -ErrorAction SilentlyContinue
if (-not $Python) {
    Write-Error "[NOSP] Python not found in PATH. Please install Python 3.10+."
    exit 1
}

$VenvPath = Join-Path $ProjectRoot "tools\training\.venv"
$VenvPy = Join-Path $VenvPath "Scripts\python.exe"

if (-not (Test-Path $VenvPy)) {
    Write-Host "[NOSP] Creating Python virtual environment in tools/training/.venv..." -ForegroundColor Yellow
    python -m venv $VenvPath
    & $VenvPy -m pip install --upgrade pip
    & $VenvPy -m pip install -e tools/training
}

Write-Host "`n[1/3] Preprocessing dataset..." -ForegroundColor Yellow
& $VenvPy tools\training\dataset_preprocessor.py

Write-Host "`n[2/3] Training Model 1: Continuous Generalizer..." -ForegroundColor Yellow
& $VenvPy tools\training\train_model1.py

Write-Host "`n[3/3] Exporting and validating ONNX artifacts..." -ForegroundColor Yellow
& $VenvPy tools\training\export_model2_onnx.py

Write-Host "`n[NOSP] Training pipeline finished. Artifacts saved to assets/neural/" -ForegroundColor Green
