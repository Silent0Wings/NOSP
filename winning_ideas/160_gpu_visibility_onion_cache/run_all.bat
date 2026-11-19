@echo off
rem Exit codes (PLAYGROUND_RULES.md): 0 PASS, 4 FAIL, 3 INCOMPLETE/NOT_IMPLEMENTED, 1 ERROR, 2 env missing.
rem Idea 160 - GPU-resident visibility, onion-cache twin of idea 149: the same tool (idea 149's build, pinned, not rebuilt
rem here), V2 alone against the three live GPU culls and the whole mesh. The gate is declared (2026-11-18, owner split).
rem   run_all.bat               full run: idea 96's 9 merged meshes, 3 seeds, every held-out far cap view
rem   run_all.bat --quick       quick run: one real tier mesh (T100k_1), 108 views, 20 rounds, real training; never a verdict
rem   run_all.bat --list        list the stages
rem Needs idea 101's finished full run (pinned), idea 149's tool (build-variants\x149, pinned by sha256; built by
rem playground\149_gpu_resident_visibility\cpp\build_tool.bat; a rebuild there needs a re-pin here), CUDA torch,
rem the RTX 3080 laptop on AC power.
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
