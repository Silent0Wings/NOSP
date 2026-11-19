# Playground idea 116 (a collision broad phase with learned pair pruning per region): the CPU timing tool, as a STANDALONE
# project. It needs no GPU and no engine library (no raylib, no ONNX runtime): the tool reads the flow's binary inputs and
# times sort-and-sweep and the learned pass on the CPU. Plan: .ignore/implementation/plan_broadphase_pair_pruning.md,
# sections 3.6 and 4.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x116.
#
# TODO(main session): the AC-power check (idea 80's and idea 97's src/tools/PowerStatusWin.cpp, compiled in place by path) is
# not wired in yet; the header of the CSV records the CPU but not the power state. Read that file's API before adding it.
cmake_minimum_required(VERSION 3.25)
project(nosp_x116_broadphase_pair_pruning LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x116_broadphase_pair_pruning uses the MSVC intrinsics (__cpuid); use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_executable(nosp_x116_broadphase_pair_pruning
    src/nosp_x116_broadphase_pair_pruning.cpp
    src/x116_io.cpp)

target_compile_definitions(nosp_x116_broadphase_pair_pruning PRIVATE _CRT_SECURE_NO_WARNINGS)
target_compile_options(nosp_x116_broadphase_pair_pruning PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)
target_include_directories(nosp_x116_broadphase_pair_pruning PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")

set_target_properties(nosp_x116_broadphase_pair_pruning PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
