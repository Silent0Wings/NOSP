# Playground idea 141 (calibrated selection with a fallback chain): the CPU decision-timing tool, as a STANDALONE project. Plan:
# .ignore/implementation/plan_selection_calibrated_fallback.md. The tool times each way of choosing a structure per view (table lookup, k-nearest vote, constant) against the
# ONNX network on CPU. It needs no engine, no GL and no raylib, so it links onnxruntime only.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x141, and links onnxruntime in place (the same onnxruntime lib and include as
# idea 100 and idea 126). Engine code is not copied.
cmake_minimum_required(VERSION 3.25)
project(nosp_x141_decision_timing LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x141_decision_timing links the MSVC-built onnxruntime; use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as the other playground tools

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)

set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
if(NOT EXISTS "${NOSP_ORT_LIB}")
    message(FATAL_ERROR "missing ${NOSP_ORT_LIB}; onnxruntime is expected under external/onnxruntime")
endif()

add_executable(nosp_x141_decision_timing
    src/nosp_x141_decision_timing.cpp)

target_compile_definitions(nosp_x141_decision_timing PRIVATE
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x141_decision_timing PRIVATE /EHsc /O2 /Ob2 /arch:AVX2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x141_decision_timing SYSTEM PRIVATE
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x141_decision_timing PRIVATE
    "${NOSP_ORT_LIB}")
target_link_options(nosp_x141_decision_timing PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x141_decision_timing PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll through onnxruntime.lib; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x141_decision_timing POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x141_decision_timing>")
endif()
