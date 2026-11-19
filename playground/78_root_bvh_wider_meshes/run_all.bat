@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 78 - idea 75's root split over bvh-index on a wider mesh set (24 Objaverse meshes and one generated scene).
rem   run_all.bat               full run: prepares the scene, then measures every mesh, cheapest first
rem   run_all.bat --quick       smoke run: the three cheapest meshes; wiring only, never a verdict
rem   run_all.bat --list        list the stages
rem Needs build\bin\nosp_datagen.exe and nosp_structsel.exe, idea 75's build-variants\x75\bin\nosp_x75_root_bvh.exe,
rem and the mesh files in external\downloads\objaverse\meshes (not committed; see configs\ATTRIBUTION.md).
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
rem Only --quick is forwarded to the integrity check (it picks the quick verdict folder).
set "MODE_ARG="
for %%A in (%*) do if /i "%%~A"=="--quick" set "MODE_ARG=--quick"
rem Integrity check first (PLAYGROUND_RULES.md rule 10), outside the flow so a flow
rem cannot certify itself. BROKEN -> verdict.json ERROR with the reason, exit 1.
call "%~dp0..\check_integrity.bat" "%~dp0." --static --write-verdict %MODE_ARG%
if errorlevel 1 exit /b 1
rem `exit /b %errorlevel%` must never sit inside a ( ) block: %errorlevel% would be
rem expanded when the block is PARSED and return 0 on a FAIL. Hence the goto.
if not exist "%~dp0scripts\run_flow.py" goto :stub
"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%

:stub
"%NOSP_PY%" "%~dp0..\_shared\stub_verdict.py" "%~dp0."
exit /b %errorlevel%
