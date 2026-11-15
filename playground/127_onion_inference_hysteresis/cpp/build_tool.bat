@echo off
rem Idea 127: configure and build nosp_x127_onion_hysteresis into build-variants\x127 (Release, MSVC + Ninja).
rem Standalone: nothing here touches the root CMakeLists.txt or build\bin. Exit 0 on success, 2 on a missing toolchain
rem piece, else 1. Not built by the coordinator's review; it is run only when the owner asks for the build.
setlocal
set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
set "VSCMAKE=C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake"
set "CMAKE_EXE=%VSCMAKE%\CMake\bin\cmake.exe"
set "NINJA_EXE=%VSCMAKE%\Ninja\ninja.exe"
for %%I in ("%~dp0..\..\..") do set "REPO=%%~fI"
set "SRC=%~dp0."
set "BIN=%REPO%\build-variants\x127"

if not exist "%VCVARS%" echo build_tool: %VCVARS% not found & exit /b 2
if not exist "%CMAKE_EXE%" echo build_tool: %CMAKE_EXE% not found & exit /b 2
if not exist "%NINJA_EXE%" echo build_tool: %NINJA_EXE% not found & exit /b 2
if not exist "%REPO%\external\onnxruntime\lib\onnxruntime.lib" echo build_tool: onnxruntime.lib not found & exit /b 2

call "%VCVARS%" >nul
if errorlevel 1 echo build_tool: vcvars64.bat failed & exit /b 2

"%CMAKE_EXE%" -S "%SRC%" -B "%BIN%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_MAKE_PROGRAM="%NINJA_EXE%" -DCMAKE_CXX_COMPILER=cl
if errorlevel 1 exit /b 1
"%CMAKE_EXE%" --build "%BIN%" --target nosp_x127_onion_hysteresis
if errorlevel 1 exit /b 1
exit /b 0
