@echo off
rem Idea 130: configure and build nosp_x130_infer into build-variants\x130 (Release, MSVC + Ninja), then run its
rem --self-check. Standalone: nothing here touches the root CMakeLists.txt or build\bin. Exit 0 on success, 2 on a missing
rem toolchain piece, else 1. The tool is not built by the playground flow: the main session builds it, then pins its sha256
rem (configs/grid_classifier.json latency.tool_sha256).
setlocal
set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
set "VSCMAKE=C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake"
set "CMAKE_EXE=%VSCMAKE%\CMake\bin\cmake.exe"
set "NINJA_EXE=%VSCMAKE%\Ninja\ninja.exe"
for %%I in ("%~dp0..\..\..") do set "REPO=%%~fI"
set "SRC=%~dp0."
set "BIN=%REPO%\build-variants\x130"

if not exist "%VCVARS%" echo build_tool: %VCVARS% not found & exit /b 2
if not exist "%CMAKE_EXE%" echo build_tool: %CMAKE_EXE% not found & exit /b 2
if not exist "%NINJA_EXE%" echo build_tool: %NINJA_EXE% not found & exit /b 2

call "%VCVARS%" >nul
if errorlevel 1 echo build_tool: vcvars64.bat failed & exit /b 2

"%CMAKE_EXE%" -S "%SRC%" -B "%BIN%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_MAKE_PROGRAM="%NINJA_EXE%" -DCMAKE_CXX_COMPILER=cl
if errorlevel 1 exit /b 1
"%CMAKE_EXE%" --build "%BIN%" --target nosp_x130_infer
if errorlevel 1 exit /b 1
"%BIN%\bin\nosp_x130_infer.exe" --self-check
if errorlevel 1 exit /b 1
exit /b 0
