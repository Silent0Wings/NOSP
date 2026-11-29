@echo off
rem Idea 227 - keep-better replayed on the draws where the picker broke the tree limit (decision 375). NOT RUN YET: fill the empty pins in
rem configs\known_bad.json first; until then the flow stops INCOMPLETE. Idea 226's tool must be built (build-variants\x226).
rem   run_all.bat               full run (6 draws, 72 meshes, 10 arms, one untimed replay per mesh; about 15 minutes)
rem   run_all.bat --quick       smoke run: the first 2 meshes of idea 225's draw C, wiring only, always INCOMPLETE
rem   run_all.bat --list        list the stages
rem Nothing is trained, picked or timed here: idea 217's models, idea 226's tool and the earlier ideas' held meshes are read by path.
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
