# Playground idea 117 (a learned search radius per cell for nearby-object queries): the CPU label and timing tool, as a
# STANDALONE project. Plan: .ignore/implementation/plan_proximity_query_radius.md, sections 3 and 4.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x117. Unlike idea 97's tool it links no engine library (no nosp_core.lib, raylib,
# onnxruntime or GL): the work is a uniform grid over the mesh's vertices and CPU timing, so nothing of the engine is needed.
cmake_minimum_required(VERSION 3.25)
project(nosp_x117_proximity_query_radius LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x117_proximity_query_radius is built with the MSVC toolchain (cpp/build_tool.bat)")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as the engine

add_executable(nosp_x117_proximity_query_radius
    src/nosp_x117_proximity_query_radius.cpp)

target_compile_definitions(nosp_x117_proximity_query_radius PRIVATE _CRT_SECURE_NO_WARNINGS)

# Single thread, no fast-math: the timing must read the same code the gate describes.
target_compile_options(nosp_x117_proximity_query_radius PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /fp:precise)

set_target_properties(nosp_x117_proximity_query_radius PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
