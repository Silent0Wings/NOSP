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

$ExportScript = Join-Path $ProjectRoot "tools\training\export_onnx.py"
if (-not (Test-Path $ExportScript)) {
    Write-Host "[NOSP] Training scripts in tools/training/ not yet scaffolded. Run when scripts are ready." -ForegroundColor Yellow
    exit 0
}

Write-Host "`n[1/4] Preprocessing dataset..." -ForegroundColor Yellow
python tools\training\dataset_preprocessor.py

Write-Host "`n[2/4] Training Model 1: Continuous Generalizer..." -ForegroundColor Yellow
python tools\training\model1_generalizer.py

Write-Host "`n[3/4] Training Model 2: Learned Lookup Table (LUT)..." -ForegroundColor Yellow
python tools\training\model2_learned_lut.py

Write-Host "`n[4/4] Exporting and validating ONNX artifacts..." -ForegroundColor Yellow
python tools\training\export_onnx.py

Write-Host "`n[NOSP] Training pipeline finished. Artifacts saved to assets/neural/" -ForegroundColor Green
