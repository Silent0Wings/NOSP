# Playground idea 181 (n orientation trees): the native tool, a STANDALONE project. Never add_subdirectory'd from the
# root, never writes to build/bin; cpp/build_tool.bat configures and builds it into build-variants/x181.
# Plan: .ignore/implementation/plan_181_orientation_trees.md.
#
# One target, nosp_x181_orient_trees: the region layout, the seen set, the tree builder (true triangle cutting,
# direction-aware cost), baselines B1 (tinybvh BuildHQ) and B2 (the same builder, whole mesh) and the counted walk.
# CPU only: no GL, no engine library, no network. tinybvh (external/tinybvh, read only) is compiled in ONE translation
# unit, src/x181_tinybvh.cpp, with /arch:AVX2 (its default builder path) and without its thread pool.
cmake_minimum_required(VERSION 3.25)
project(nosp_x181_orient_trees LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x181_orient_trees is built with the MSVC toolchain (cpp/build_tool.bat)")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
if(NOT EXISTS "${NOSP_ROOT}/external/tinybvh/tiny_bvh.h")
    message(FATAL_ERROR "missing ${NOSP_ROOT}/external/tinybvh/tiny_bvh.h")
endif()

add_executable(nosp_x181_orient_trees
    src/nosp_x181_orient_trees.cpp
    src/x181_tinybvh.cpp)
set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/src/x181_tinybvh.cpp" PROPERTIES COMPILE_OPTIONS "/arch:AVX2;/W0")

target_compile_definitions(nosp_x181_orient_trees PRIVATE _CRT_SECURE_NO_WARNINGS NOMINMAX)
target_compile_options(nosp_x181_orient_trees PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)
target_include_directories(nosp_x181_orient_trees PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_include_directories(nosp_x181_orient_trees SYSTEM PRIVATE "${NOSP_ROOT}/external/tinybvh")
target_link_options(nosp_x181_orient_trees PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x181_orient_trees PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
