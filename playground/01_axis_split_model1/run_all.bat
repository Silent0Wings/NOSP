@echo off
rem Idea 01 - axis-split Model 1: dataset -> audit -> train -> export -> eval -> summary.
rem   run_all.bat               full run (~1 h)
rem   run_all.bat --quick       smoke run (~2-3 min)
rem   run_all.bat --dataset P   reuse an existing .nospds
setlocal
call "%~dp0..\_shared\env.bat"
if errorlevel 1 exit /b %errorlevel%
"%NOSP_PY%" "%~dp0scripts\run_flow.py" %*
exit /b %errorlevel%
