# Playground idea 120 (a frustum test that stops early on tree nodes fully inside the view): the CPU walk-timing tool, as a
# STANDALONE project. It times the frustum walk over idea 100's tree with the standard hierarchical baseline, the exact
# early stop and the learned early stop. CPU only: no GL window, no engine library, nothing from the engine is linked.
# Plan: .ignore/implementation/plan_frustum_early_stop.md, sections 3.3 and 3.5.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x120.
cmake_minimum_required(VERSION 3.25)
project(nosp_x120_frustum_early_stop LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x120_frustum_early_stop is built with the MSVC toolchain (cl), as the other playground tools")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_executable(nosp_x120_frustum_early_stop
    src/nosp_x120_frustum_early_stop.cpp
    src/x120_io.cpp)

target_include_directories(nosp_x120_frustum_early_stop PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")

target_compile_options(nosp_x120_frustum_early_stop PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive-)

set_target_properties(nosp_x120_frustum_early_stop PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
