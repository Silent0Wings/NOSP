@echo off
setlocal
cd /d "%~dp0\..\.."

echo ===================================================
echo [NOSP] Cleaning Build Artifacts
echo ===================================================

if exist "build" (
    echo [NOSP] Removing build directory...
    rmdir /s /q "build"
)

if exist ".pytest_cache" rmdir /s /q ".pytest_cache"
for /d /r . %%d in (__pycache__) do @if exist "%%d" rmdir /s /q "%%d"

echo [NOSP] Clean complete.
endlocal
