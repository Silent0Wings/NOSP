@echo off
setlocal
cd /d "%~dp0\..\.."

set BUILD_TYPE=Release
if "%~1" neq "" set BUILD_TYPE=%~1

rem build\ is a single-config Ninja tree (CMAKE_BUILD_TYPE=Release), where --config is
rem ignored: refuse any other type instead of building Release under a Debug banner.
if /i not "%BUILD_TYPE%"=="Release" goto :wrong_type

echo ===================================================
echo [NOSP] Building Engine (Target: %BUILD_TYPE%)
echo ===================================================

if not exist "build\CMakeCache.txt" (
    echo [NOSP] Configuring CMake project...
    cmake --preset release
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
exit /b 0

:wrong_type
echo [NOSP] build.bat builds only the Release tree build\ - "%BUILD_TYPE%" would be silently ignored.
echo [NOSP] For a Debug build use: cmake --preset debug ^&^& cmake --build --preset debug
exit /b 2
