@echo off
rem Shared environment for every playground flow. CALL this from a flow's
rem run_all.bat (no setlocal here, so the variables reach the caller).
rem Sets NOSP_ROOT, NOSP_PY, NOSP_BIN and fails with exit code 2 when the
rem build or the training venv is missing.

for %%I in ("%~dp0..\..") do set "NOSP_ROOT=%%~fI"
set "NOSP_PY=%NOSP_ROOT%\tools\training\.venv\Scripts\python.exe"
set "NOSP_BIN=%NOSP_ROOT%\build\bin"

rem UTF-8 for every flow, not just for users who remembered to set it.
rem `flow_common.run` decodes each child's output as UTF-8 and then echoes the
rem tail; under the Windows console's default cp1252 that echo raises
rem UnicodeEncodeError inside the stage (observed on any tool whose output
rem carries a non-ASCII byte), which aborts the stage and the whole flow. Setting
rem it here fixes every flow at once instead of each stage defensively.
set "PYTHONIOENCODING=utf-8"
set "PYTHONUTF8=1"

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
