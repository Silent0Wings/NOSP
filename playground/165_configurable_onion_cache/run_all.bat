@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 environment missing.
rem Idea 165 - configurable onion cache (parent: winner 160). The tool is this idea's own build (cpp\, build-variants\x165,
rem pinned by sha256); its V2 is idea 149's V2, checked against the pinned reference tool (build-variants\x149).
rem   run_all.bat               full run: idea 96's 9 merged meshes, 3 seeds, 108 held-out views each (estimate first)
rem   run_all.bat --quick       quick run: one real tier mesh (T100k_1), 12 views, a 2-point grid; never a verdict
rem   run_all.bat --list        list the stages
rem Needs the tool built (cpp\build_tool.bat), idea 149's reference tool, idea 149's trained weights and idea 101's and
rem idea 95's finished outputs (all pinned); the RTX 3080 laptop on AC power.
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
