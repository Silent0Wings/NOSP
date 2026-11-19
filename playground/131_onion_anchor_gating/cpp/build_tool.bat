@echo off
rem Idea 131: configure and build nosp_x131_onion_anchor into build-variants\x131 (Release, MSVC + Ninja).
rem Standalone: nothing here touches the root CMakeLists.txt or build\bin. Exit 0 on success, 2 on a missing toolchain
rem piece, else 1. The tool is not built by the playground flow: it is built here, then its sha256 is pinned in the config.
setlocal
set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
set "VSCMAKE=C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake"
set "CMAKE_EXE=%VSCMAKE%\CMake\bin\cmake.exe"
set "NINJA_EXE=%VSCMAKE%\Ninja\ninja.exe"
for %%I in ("%~dp0..\..\..") do set "REPO=%%~fI"
set "SRC=%~dp0."
set "BIN=%REPO%\build-variants\x131"

if not exist "%VCVARS%" echo build_tool: %VCVARS% not found & exit /b 2
if not exist "%CMAKE_EXE%" echo build_tool: %CMAKE_EXE% not found & exit /b 2
if not exist "%NINJA_EXE%" echo build_tool: %NINJA_EXE% not found & exit /b 2

call "%VCVARS%" >nul
if errorlevel 1 echo build_tool: vcvars64.bat failed & exit /b 2

"%CMAKE_EXE%" -S "%SRC%" -B "%BIN%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_MAKE_PROGRAM="%NINJA_EXE%" -DCMAKE_CXX_COMPILER=cl
if errorlevel 1 exit /b 1
"%CMAKE_EXE%" --build "%BIN%" --target nosp_x131_onion_anchor
if errorlevel 1 exit /b 1
exit /b 0
