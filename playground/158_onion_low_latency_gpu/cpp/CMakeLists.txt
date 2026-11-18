# Playground idea 158 (onion low-latency inference on the GPU): the tool, as a STANDALONE project. Plan:
# .ignore/implementation/plan_onion_low_latency_gpu.md. It links no engine library: the GPU work is OpenGL 4.3 compute and
# indirect draws in the tool's own hidden-window context. Configured and built by cpp/build_tool.bat into build-variants/x158.
cmake_minimum_required(VERSION 3.25)
project(nosp_x158_onion_low_latency LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x158_onion_low_latency uses the MSVC toolchain (WGL, opengl32.lib)")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")

add_executable(nosp_x158_onion_low_latency src/nosp_x158_onion_low_latency.cpp)

# /fp:precise: no fused multiply-add on the CPU side, so the CPU rule matches the GPU's `precise` operations.
target_compile_definitions(nosp_x158_onion_low_latency PRIVATE _CRT_SECURE_NO_WARNINGS)
target_compile_options(nosp_x158_onion_low_latency PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0 /fp:precise)
target_link_libraries(nosp_x158_onion_low_latency PRIVATE opengl32.lib gdi32.lib kernel32.lib user32.lib)
target_link_options(nosp_x158_onion_low_latency PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x158_onion_low_latency PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
