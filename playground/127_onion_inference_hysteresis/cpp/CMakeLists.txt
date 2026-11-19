# Idea 127: the onion inference-hysteresis timing tool (nosp_x127_onion_hysteresis). Standalone: it links ONNX Runtime only
# (no raylib, no GPU, no engine library). Built by build_tool.bat into build-variants/x127. The root CMakeLists.txt and
# build/bin are not touched. The ONNX Runtime library and DLL are the ones of external/onnxruntime (as idea 100's tool).
cmake_minimum_required(VERSION 3.20)
project(nosp_x127_onion_hysteresis LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")
if(NOT CMAKE_BUILD_TYPE)
    set(CMAKE_BUILD_TYPE Release)
endif()

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_ORT_ROOT "${NOSP_ROOT}/external/onnxruntime")
set(NOSP_ORT_LIB "${NOSP_ORT_ROOT}/lib/onnxruntime.lib")

if(NOT EXISTS "${NOSP_ORT_LIB}")
    message(FATAL_ERROR "onnxruntime.lib not found at ${NOSP_ORT_LIB}")
endif()

add_executable(nosp_x127_onion_hysteresis src/main.cpp)

# /fp:precise and no /arch:AVX2: no fused multiply-add, so the O(1) reuse test rounds exactly as the Python replay
# (scripts/onion_hysteresis_core.py reuses_fast) and the recompute flags compare equal.
target_compile_options(nosp_x127_onion_hysteresis PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0 /fp:precise)
target_include_directories(nosp_x127_onion_hysteresis SYSTEM PRIVATE "${NOSP_ORT_ROOT}/include")
target_link_libraries(nosp_x127_onion_hysteresis PRIVATE "${NOSP_ORT_LIB}")
target_link_options(nosp_x127_onion_hysteresis PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x127_onion_hysteresis PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${NOSP_ROOT}/build-variants/x127/bin")

# The exe imports onnxruntime.dll; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ORT_ROOT}/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x127_onion_hysteresis POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ORT_ROOT}/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x127_onion_hysteresis>")
endif()
