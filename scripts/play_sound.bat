@echo off
REM Plays one of 10 standard Windows system sounds based on the parameter (1-10)
set "SOUND=tada.wav"

if "%1"=="1" set "SOUND=tada.wav"
if "%1"=="2" set "SOUND=ding.wav"
if "%1"=="3" set "SOUND=chord.wav"
if "%1"=="4" set "SOUND=chimes.wav"
if "%1"=="5" set "SOUND=notify.wav"
if "%1"=="6" set "SOUND=recycle.wav"
if "%1"=="7" set "SOUND=ringout.wav"
if "%1"=="8" set "SOUND=Windows Background.wav"
if "%1"=="9" set "SOUND=Windows Error.wav"
if "%1"=="10" set "SOUND=Windows Navigation Start.wav"

powershell -c "(New-Object Media.SoundPlayer 'C:\Windows\Media\%SOUND%').PlaySync();" 2>nul
exit /b 0
