@echo off
rem Idea 10_partitioner_gradient_whole_view - NOT IMPLEMENTED YET. Exits 3 so it is never mistaken for a finished flow.
rem When implementing: put scripts in scripts\, configs in configs\, and have
rem scripts\run_flow.py write data\, runs\, reports\ inside this folder (see 01_axis_split_model1).
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
if exist "%~dp0scripts\run_flow.py" (
    "%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
    exit /b %errorlevel%
)
echo [10_partitioner_gradient_whole_view] flow not implemented yet - see README.md and todo.md entry partitioner-gradient-whole-view
exit /b 3
