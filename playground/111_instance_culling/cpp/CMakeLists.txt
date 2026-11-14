# Playground idea 111 (per-instance culling of many copies of one mesh): the CPU cull-pass tool, as a STANDALONE project.
# Plan: .ignore/implementation/plan_instance_culling.md, sections 3 and 4 (REDESIGNED 2026-11-13). DRAFT: not built, not run.
#
# The tool is pure C++ with the Windows API only (power status, CPU name): no raylib, no engine code, no GPU. It is never
# add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. cpp/build_tool.bat configures and builds it
# into build-variants/x111.
cmake_minimum_required(VERSION 3.25)
project(nosp_x111_instance_culling LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x111_instance_culling is written for the MSVC toolchain (Windows API calls); use MSVC")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as the engine's libraries

add_executable(nosp_x111_instance_culling
    src/nosp_x111_instance_culling.cpp)

target_compile_definitions(nosp_x111_instance_culling PRIVATE _CRT_SECURE_NO_WARNINGS)
target_compile_options(nosp_x111_instance_culling PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive-)
target_link_libraries(nosp_x111_instance_culling PRIVATE advapi32.lib)
target_link_options(nosp_x111_instance_culling PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x111_instance_culling PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
