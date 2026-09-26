@echo off
setlocal
cd /d "%~dp0\.."

echo ===================================================
echo [NOSP] Training Neural Slicing Models (PyTorch -> ONNX)
echo ===================================================

where python >nul 2>nul
if errorlevel 1 (
    echo [NOSP] Python not found in PATH. Please install Python 3.10+.
    exit /b 1
)

if not exist "tools\training\export_onnx.py" (
    echo [NOSP] Training scripts in tools/training/ not yet scaffolded.
    exit /b 0
)

echo [1/4] Preprocessing dataset...
python tools\training\dataset_preprocessor.py

echo [2/4] Training Model 1: Continuous Generalizer...
python tools\training\model1_generalizer.py

echo [3/4] Training Model 2: Learned Lookup Table (LUT)...
python tools\training\model2_learned_lut.py

echo [4/4] Exporting and validating ONNX artifacts...
python tools\training\export_onnx.py

echo [NOSP] Training pipeline finished. Artifacts saved to assets/neural/
endlocal
