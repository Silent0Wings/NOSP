@echo off
rem Idea 217 - a learned per-node rebuild picker for drifting motion (gate C, the owner's pick, decision 345). Follows winner 205
rem and idea 203's count. NOT RUN YET: the flow stops INCOMPLETE until the tool is built and every pin of the config is filled.
rem   run_all.bat               full run (newly drawn held meshes, drift motion, GPU for the networks)
rem   run_all.bat --quick       smoke run: 2 meshes, 64 frames, 2 paths, 3 timed rounds, wiring only, always INCOMPLETE
rem   run_all.bat --list        list the stages
rem Build the tool first with playground\217_drift_node_picker\cpp\build_tool.bat (its sha256 is pinned in configs\drift_picker.json).
rem Networks train on the GPU only (scripts\picker_models.py refuses any other device). The tree arms are fitted by
rem scripts\fit_trees.py in the TABULAR environment (tools\tabular\.venv); the flow runs under the standard interpreter.
setlocal

call "%~dp0..\_shared\env.bat"

if errorlevel 1 exit /b %errorlevel%

set "MODE_ARG="

for %%A in (%*) do if /i "%%~A"=="--quick" set "MODE_ARG=--quick"

rem Integrity check first (PLAYGROUND_RULES.md rule 10), outside the flow so a flow cannot certify itself.

call "%~dp0..\check_integrity.bat" "%~dp0." --static --write-verdict %MODE_ARG%

if errorlevel 1 exit /b 1

if not exist "%~dp0scripts\run_flow.py" goto :stub

"%NOSP_PY%" -B "%~dp0scripts\run_flow.py" %*

exit /b %errorlevel%

:stub

"%NOSP_PY%" -B "%~dp0..\_shared\stub_verdict.py" "%~dp0."

exit /b %errorlevel%
