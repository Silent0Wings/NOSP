@echo off
rem Idea 210: build nosp_x210_lookup.exe (the native table lookup timer) into build-variants\x210\bin with MSVC.
rem One source file, no dependency. Exit 0 on success, 2 on a missing toolchain piece, else 1.
setlocal
set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
for %%I in ("%~dp0..\..\..") do set "REPO=%%~fI"
set "BIN=%REPO%\build-variants\x210\bin"
if not exist "%VCVARS%" echo build_tool: %VCVARS% not found & exit /b 2
call "%VCVARS%" >nul
if errorlevel 1 echo build_tool: vcvars64.bat failed & exit /b 2
if not exist "%BIN%" mkdir "%BIN%"
cl /nologo /std:c++17 /O2 /arch:AVX2 /fp:precise /EHsc /W4 /MD /Fo"%BIN%\\" /Fe"%BIN%\nosp_x210_lookup.exe" "%~dp0lookup_timer.cpp"
if errorlevel 1 exit /b 1
exit /b 0
