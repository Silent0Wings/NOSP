# Playground idea 130 (view-parameter grid classifier): the native per-view latency tool, as a STANDALONE project
# (rework 2026-11-16, owner request). Plan: .ignore/implementation/plan_view_param_grid_classifier.md, section 6.
# It times one grid_classifier call per view on the CPU: ONNX Runtime C++ API (threads 1 / 2 / 4, ORT_ENABLE_ALL, fixed
# batch 1, IoBinding over pre-allocated buffers) and a hand-written float32 AVX2 + FMA MLP over the same weights.
#
# Modelled on playground/131_onion_anchor_gating/cpp/. It is never add_subdirectory'd from the root CMakeLists.txt and
# never writes to build/bin. It is configured and built by cpp/build_tool.bat into build-variants/x130, and links only the
# ONNX Runtime import library in place (no engine code is needed). No GPU is used.
cmake_minimum_required(VERSION 3.25)
project(nosp_x130_infer LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x130_infer is built with the MSVC toolchain (cpp/build_tool.bat)")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as the ONNX Runtime import library

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
if(NOT EXISTS "${NOSP_ORT_LIB}")
    message(FATAL_ERROR "missing ${NOSP_ORT_LIB} (external/onnxruntime)")
endif()

add_executable(nosp_x130_infer src/nosp_x130_infer.cpp)

# /arch:AVX2: VEX encoding throughout (no SSE / AVX transition cost around the intrinsics); the tool checks AVX2 + FMA at
# start-up and exits 1 on a CPU without them. /fp:precise: the compiler adds no contraction of its own; the MLP's FMAs are
# the explicit intrinsics, checked against ONNX Runtime on every feature row before timing.
target_compile_options(nosp_x130_infer PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0 /fp:precise /arch:AVX2)

target_include_directories(nosp_x130_infer SYSTEM PRIVATE "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x130_infer PRIVATE "${NOSP_ORT_LIB}" kernel32.lib)
target_link_options(nosp_x130_infer PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x130_infer PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x130_infer POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x130_infer>")
endif()
