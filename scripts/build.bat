@echo off
setlocal
cd /d "%~dp0\.."

set BUILD_TYPE=Release
if "%~1" neq "" set BUILD_TYPE=%~1

echo ===================================================
echo [NOSP] Building Engine (Target: %BUILD_TYPE%)
echo ===================================================

if not exist "build\CMakeCache.txt" (
    echo [NOSP] Configuring CMake project...
    cmake -B build -S . -DCMAKE_BUILD_TYPE=%BUILD_TYPE% -DNOSP_BUILD_BENCHMARKS=OFF
    if errorlevel 1 (
        echo [NOSP] CMake configuration failed.
        exit /b 1
    )
)

echo [NOSP] Compiling targets...
cmake --build build --config %BUILD_TYPE%
if errorlevel 1 (
    echo [NOSP] Compilation failed!
    exit /b 1
)

echo [NOSP] Build succeeded. Output: build\bin\nosp_app.exe
endlocal
