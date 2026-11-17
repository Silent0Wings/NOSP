# Playground idea 131 (onion anchor gating): the replay tool, as a STANDALONE project. Plan: .ignore/implementation/
# plan_onion_anchor_gating.md, sections 3 and 4. It times the decision of each arm per frame (anchor lookup and envelope test,
# and the network's inference on a miss) on the CPU, one ONNX Runtime session on one thread.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x131, and links the engine's already-built library (build/nosp_core.lib) and the
# ONNX Runtime import library in place. The engine's AnisotropicRadiusMap.cpp is compiled BY PATH (the conformal bound the
# self-check checks against; the tool's own envelope and lookup mirror the Python core). Nothing is copied from the engine.
# No GPU is used, so no hybrid-graphics export is compiled in.
cmake_minimum_required(VERSION 3.25)
project(nosp_x131_onion_anchor LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x131_onion_anchor links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as nosp_core.lib

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")

set(NOSP_CORE_LIB "${NOSP_BUILD}/nosp_core.lib")
set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
set(ENGINE_CONFORMAL_SRC "${NOSP_ROOT}/src/neural/AnisotropicRadiusMap.cpp")
foreach(_path "${NOSP_CORE_LIB}" "${NOSP_ORT_LIB}" "${ENGINE_CONFORMAL_SRC}")
    if(NOT EXISTS "${_path}")
        message(FATAL_ERROR "missing ${_path}; build the engine first (cmake --build build --target nosp_structsel)")
    endif()
endforeach()

add_executable(nosp_x131_onion_anchor
    src/nosp_x131_onion_anchor.cpp
    "${ENGINE_CONFORMAL_SRC}")

# /fp:precise and no /arch:AVX2: no fused multiply-add is emitted, so the per-frame lookup's products and sums round exactly
# as the Python replay's (scripts/onion_anchor_core.py locate_fast / serves_fast), and the recompute flags compare equal.
target_compile_options(nosp_x131_onion_anchor PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0 /fp:precise)

target_include_directories(nosp_x131_onion_anchor PRIVATE "${NOSP_ROOT}/include")
target_include_directories(nosp_x131_onion_anchor SYSTEM PRIVATE "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x131_onion_anchor PRIVATE
    "${NOSP_ORT_LIB}" "${NOSP_CORE_LIB}"
    kernel32.lib user32.lib advapi32.lib)
target_link_options(nosp_x131_onion_anchor PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x131_onion_anchor PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x131_onion_anchor POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x131_onion_anchor>")
endif()
