@echo off
rem Run one playground idea under the hardware preflight, with CPU load sampled
rem during the run (.ignore\HARDWARE_ENVIRONMENT_WARNING.md).
rem   run_measured.bat <idea folder> [run_all.bat args...]
rem   run_measured.bat 10_frustum_cell_partition --quick
rem   set NOSP_MEASURED_ENFORCE=1 to gate a timing-based idea (exit 4 / 6)
rem The record lands next to verdict.json as hardware_run.md / hardware_run.json
rem (+ .PREFLIGHT_FAILED / .LOAD_INVALID markers). This file sits outside every
rem idea folder and outside _shared, so no flow_sha256 / shared_sha256 changes and
rem no recorded verdict goes stale. Default is record-only: the idea's own exit
rem code is returned unchanged.
setlocal
call "%~dp0_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
if "%~1"=="" goto :usage
set "NOSP_IDEA=%~1"
if not exist "%NOSP_IDEA%\run_all.bat" set "NOSP_IDEA=%~dp0%~1"
set "NOSP_ENFORCE="
if "%NOSP_MEASURED_ENFORCE%"=="1" set "NOSP_ENFORCE=--enforce"
shift
set "NOSP_ARGS="
:collect
if "%~1"=="" goto :run
set NOSP_ARGS=%NOSP_ARGS% %1
shift
goto :collect
:run
"%NOSP_PY%" "%NOSP_ROOT%\tools\bench\run_measured.py" %NOSP_ENFORCE% %NOSP_MEASURED_ARGS% --playground "%NOSP_IDEA%" %NOSP_ARGS%
exit /b %errorlevel%

:usage
echo usage: run_measured.bat ^<idea folder^> [run_all.bat args...]
exit /b 3
