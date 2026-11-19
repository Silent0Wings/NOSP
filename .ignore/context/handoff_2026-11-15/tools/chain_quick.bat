@echo off
rem usage: chain_quick.bat <idea_folder> <N> : build into build-variants\x<N>, pin the config, tests, then the measured quick run.
set "SP=C:\Users\Gica\AppData\Local\Temp\claude\102accb9a714f945\ee711c67-63be-4980-a173-79cb51cd70d4\scratchpad"
cd /d C:\Users\Gica\Github_Clones\NOSP-
echo CHAIN build %1
call playground\%1\cpp\build_tool.bat > "%SP%\build%2.txt" 2>&1
if errorlevel 1 (echo StepFailed: build, see build%2.txt & exit /b 11)
echo CHAIN pin
for %%C in (playground\%1\configs\*.json) do python "%SP%\pin_config.py" "%%C" || (echo StepFailed: pin & exit /b 12)
echo CHAIN tests
python -m pytest -q playground\%1\tests || (echo StepFailed: tests & exit /b 13)
echo CHAIN quick
call playground\run_measured.bat %1 --quick
