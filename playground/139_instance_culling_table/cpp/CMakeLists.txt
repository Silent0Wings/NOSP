# Playground idea 139 (idea 111's instance culling made to earn its saving): the CPU cull-pass tool with the camera-cell
# table, the per-instance logistic arm and the native MLP arm, as a STANDALONE project with its own target (idea 111's tool
# is not edited). Plan: .ignore/implementation/plan_instance_culling_table.md, sections 3 and 4 (2026-11-16). Not built yet.
#
# Pure C++ with the Windows API only (power status, CPU name): no raylib, no engine code, no GPU. Never add_subdirectory'd
# from the root CMakeLists.txt; cpp/build_tool.bat configures and builds it into build-variants/x139.
cmake_minimum_required(VERSION 3.25)
project(nosp_x139_instance_table LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x139_instance_table is written for the MSVC toolchain (Windows API calls); use MSVC")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")

add_executable(nosp_x139_instance_table
    src/nosp_x139_instance_table.cpp)

target_compile_definitions(nosp_x139_instance_table PRIVATE _CRT_SECURE_NO_WARNINGS)
# /arch:AVX2 lets the logistic and MLP loops vectorise (the 5900HS has AVX2). /fp:precise (the default) keeps the camera
# cell's float64 arithmetic identical to the Python reference (no contraction into FMA), so the cell ids agree exactly.
target_compile_options(nosp_x139_instance_table PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /arch:AVX2 /fp:precise)
target_link_libraries(nosp_x139_instance_table PRIVATE advapi32.lib)
target_link_options(nosp_x139_instance_table PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x139_instance_table PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
