@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 210 - denser stored views, a VARIANT of winner 81. Winner 81's picker (idea 75's kNN on the level-13 store) against
rem the refit kNN on the store with views about 10 degrees (gap 9) from the test views (idea 208's stored views and picks,
rem read only), and idea 207's random forest at that gap (refit and timed on the CPU in the TABULAR environment).
rem Timed with idea 80's built tool. Needs idea 208's full outputs and idea 80's tool (build-variants\x80, built by its
rem cpp\build_tool.bat), and an AC-powered machine on the Turbo power plan.
rem   run_all.bat --quick   one mesh, 5 timed rounds, wiring only; ends INCOMPLETE (exit 3)
rem   run_all.bat           the full flow (three meshes)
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
