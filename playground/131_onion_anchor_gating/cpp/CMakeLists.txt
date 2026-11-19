# Playground idea 131 (onion anchor gating): the replay tool, as a STANDALONE project. Plan: .ignore/implementation/
# plan_onion_anchor_gating.md, sections 3 and 4. It times the decision of each arm per frame on the GPU: the anchor lookup
# and envelope test, and the network's inference on a miss, are OpenGL 4.3 compute passes (2026-11-18, owner's rule: live
# inference on the GPU, the answer stays there). No ONNX Runtime is linked: the flow hands the network's layers as a file.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x131, and links the engine's already-built library (build/nosp_core.lib) in place.
# The engine's AnisotropicRadiusMap.cpp is compiled BY PATH (the conformal bound the self-check checks against; the tool's
# own envelope and lookup mirror the Python core). Nothing is copied from the engine. The GL context is the tool's own (a
# hidden window through WGL, no raylib); the shaders are string literals in the source. The exe exports the hybrid-graphics
# hints (NvOptimusEnablement, AmdPowerXpressRequestHighPerformance) so the discrete GPU is used.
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
set(ENGINE_CONFORMAL_SRC "${NOSP_ROOT}/src/neural/AnisotropicRadiusMap.cpp")
foreach(_path "${NOSP_CORE_LIB}" "${ENGINE_CONFORMAL_SRC}")
    if(NOT EXISTS "${_path}")
        message(FATAL_ERROR "missing ${_path}; build the engine first (cmake --build build --target nosp_structsel)")
    endif()
endforeach()

add_executable(nosp_x131_onion_anchor
    src/nosp_x131_onion_anchor.cpp
    "${ENGINE_CONFORMAL_SRC}")

# /fp:precise and no /arch:AVX2: no fused multiply-add is emitted, so the CPU side of the lookup check rounds exactly as the
# Python replay's (scripts/onion_anchor_core.py locate_fast / serves_fast); the GPU pass uses `precise` for the same reason.
target_compile_options(nosp_x131_onion_anchor PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0 /fp:precise)

target_include_directories(nosp_x131_onion_anchor PRIVATE "${NOSP_ROOT}/include")

target_link_libraries(nosp_x131_onion_anchor PRIVATE
    "${NOSP_CORE_LIB}"
    opengl32.lib gdi32.lib kernel32.lib user32.lib advapi32.lib)
target_link_options(nosp_x131_onion_anchor PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x131_onion_anchor PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
