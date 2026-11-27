@echo off
rem Idea 216 (shadow rays with the learned surface, timed): configure and build nosp_x216_shadow_timed into
rem build-variants\x216 (Release, MSVC + Ninja). Standalone: nothing here touches the root CMakeLists.txt or build\bin.
rem The shaders are embedded at configure time. Exit 0 on success, 2 on a missing toolchain piece, else 1.
rem The main session builds, then pins the exe and the source in configs\timed.json (tool_sha256, tool_source_sha256).
setlocal
set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
set "VSCMAKE=C:\Program Files\Microsoft Visual Studio\2022\Community\Common7\IDE\CommonExtensions\Microsoft\CMake"
set "CMAKE_EXE=%VSCMAKE%\CMake\bin\cmake.exe"
set "NINJA_EXE=%VSCMAKE%\Ninja\ninja.exe"
for %%I in ("%~dp0..\..\..") do set "REPO=%%~fI"
set "SRC=%~dp0."
set "BIN=%REPO%\build-variants\x216"

if not exist "%VCVARS%" echo build_tool: %VCVARS% not found & exit /b 2
if not exist "%CMAKE_EXE%" echo build_tool: %CMAKE_EXE% not found & exit /b 2
if not exist "%NINJA_EXE%" echo build_tool: %NINJA_EXE% not found & exit /b 2

call "%VCVARS%" >nul
if errorlevel 1 echo build_tool: vcvars64.bat failed & exit /b 2

"%CMAKE_EXE%" -S "%SRC%" -B "%BIN%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_MAKE_PROGRAM="%NINJA_EXE%" -DCMAKE_CXX_COMPILER=cl
if errorlevel 1 exit /b 1
"%CMAKE_EXE%" --build "%BIN%" --target nosp_x216_shadow_timed
if errorlevel 1 exit /b 1
exit /b 0
