@echo off
rem Shared environment for every playground flow. CALL this from a flow's
rem run_all.bat (no setlocal here, so the variables reach the caller).
rem Sets NOSP_ROOT, NOSP_PY, NOSP_BIN and fails with exit code 2 when the
rem build or the training venv is missing.

for %%I in ("%~dp0..\..") do set "NOSP_ROOT=%%~fI"
set "NOSP_PY=%NOSP_ROOT%\tools\training\.venv\Scripts\python.exe"
set "NOSP_BIN=%NOSP_ROOT%\build\bin"

if not exist "%NOSP_PY%" (
    echo [playground] training venv not found: %NOSP_PY%
    echo [playground] create it per tools\training\README or plan_python_training_environment.md
    exit /b 2
)
if not exist "%NOSP_BIN%\nosp_datagen.exe" (
    echo [playground] build not found: %NOSP_BIN%\nosp_datagen.exe
    echo [playground] build first:  cmake -B build -S . -DCMAKE_BUILD_TYPE=Release ^&^& cmake --build build --config Release
    exit /b 2
)
exit /b 0
