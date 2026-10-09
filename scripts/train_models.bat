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

powershell -ExecutionPolicy Bypass -File "%~dp0train_models.ps1"
endlocal
