@echo off
setlocal
cd /d "%~dp0\..\.."

echo ===================================================
echo [NOSP] Launching Neural Optimal Spatial Partitioning
echo ===================================================

if not exist "build\bin\nosp_app.exe" (
    echo [NOSP] Executable not found. Running build first...
    call "%~dp0..\build\build.bat"
    if errorlevel 1 (
        echo [NOSP] Build failed. Cannot launch application.
        pause
        exit /b 1
    )
)

echo [NOSP] Running build\bin\nosp_app.exe...
start "" "build\bin\nosp_app.exe"
endlocal
