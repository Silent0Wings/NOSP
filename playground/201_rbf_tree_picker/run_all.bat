@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 201 - a radial basis network as the per-view tree picker (a variant of idea 188). CUDA for the network only;
rem counting is CPU. Both tools must be built first: idea 188's cpp\build_tool.bat (build-variants\x188) and this
rem idea's cpp\build_tool.bat (build-variants\x201).
rem   run_all.bat --quick   three smallest meshes, wiring only; ends INCOMPLETE (exit 3)
rem   run_all.bat           the full flow
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
set "MODE_ARG="
for %%A in (%*) do if /i "%%~A"=="--quick" set "MODE_ARG=--quick"
call "%~dp0..\check_integrity.bat" "%~dp0." --static --write-verdict %MODE_ARG%
if errorlevel 1 exit /b 1
if not exist "%~dp0scripts\run_flow.py" goto :stub
"%NOSP_PY%" -B "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%

:stub
"%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."
exit /b %errorlevel%
