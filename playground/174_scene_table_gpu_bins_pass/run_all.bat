@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem MEASUREMENT ONLY (step 1, owner_decisions items 184 (1) and 186): the room for GPU bins, with the t147_oracle arm. No pass or fail.
rem Idea 173 (copy of 168) - scene stored tables: idea 145's table (t145) and idea 147's normal bins (t147) per object of idea 166's scene,
rem one stored table per mesh and seed. No network anywhere.
rem   run_all.bat               the full run (owner's declared gate; needs the quick run's measured rates first)
rem   run_all.bat --quick       quick run: S10, the walk-through and slow sets, one seed; ends INCOMPLETE; never a result
rem   run_all.bat --list        list the stages
rem Needs this idea's tool (cpp\build_tool.bat, pinned in configs\scene_stored_tables.json) and idea 166's scene files,
rem idea 132's answer tables, idea 95's meshes (all pinned). The renderer must be the RTX 3080 laptop GPU.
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
