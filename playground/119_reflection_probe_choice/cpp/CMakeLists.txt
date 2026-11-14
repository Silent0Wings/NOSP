# Playground idea 119 (learned reflection probe choice per region from the camera position): the GPU tool, as a STANDALONE
# project. It is idea 97's tool pattern with a reflective probe-sampling shader in place of the pick timing.
# Plan: .ignore/implementation/plan_reflection_probe_choice.md, sections 3.6 and 4.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x119, and links raylib in place. Idea 97's GL timer (x97_gl_timer.cpp) is compiled BY
# PATH from playground/97_occlusion_pick_cost/cpp/src, unchanged. No engine library is linked: the tool does not use one.
#
# Option NOSP_X119_DISCRETE_EXPORTS (default ON) compiles the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance
# exports into the exe. The exports are read by the driver when the exe starts, so they cannot be switched off at run time.
cmake_minimum_required(VERSION 3.25)
project(nosp_x119_reflection_probe_choice LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x119_reflection_probe_choice links MSVC-built raylib; use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as the engine's raylib build

option(NOSP_X119_DISCRETE_EXPORTS "Export the hybrid-graphics hints that ask the driver for the discrete GPU" ON)
if(NOSP_X119_DISCRETE_EXPORTS)
    set(NOSP_X119_DISCRETE_EXPORTS_VALUE 1)
else()
    set(NOSP_X119_DISCRETE_EXPORTS_VALUE 0)
endif()

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")
set(X97_SRC "${NOSP_ROOT}/playground/97_occlusion_pick_cost/cpp/src")

set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
if(NOT EXISTS "${NOSP_RAYLIB_LIB}")
    message(FATAL_ERROR "missing ${NOSP_RAYLIB_LIB}; build the engine first (cmake --build build --target nosp_structsel)")
endif()
foreach(_src "${X97_SRC}/x97_gl_timer.cpp" "${X97_SRC}/x97_gl_timer.hpp")
    if(NOT EXISTS "${_src}")
        message(FATAL_ERROR "missing idea 97 timer source ${_src}")
    endif()
endforeach()

if(NOT EXISTS "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp" OR NOT EXISTS "${NOSP_ROOT}/src/tools/PowerStatus.hpp")
    message(FATAL_ERROR "missing the AC power check (src/tools/PowerStatus.hpp, PowerStatusWin.cpp)")
endif()

# The AC power check is compiled in place by path, as idea 97 does; the tool uses only AcLineStatus().
add_executable(nosp_x119_reflection_probe_choice
    src/nosp_x119_reflection_probe_choice.cpp
    "${X97_SRC}/x97_gl_timer.cpp"
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

target_compile_definitions(nosp_x119_reflection_probe_choice PRIVATE
    GRAPHICS_API_OPENGL_33
    PLATFORM_DESKTOP
    NOSP_X119_DISCRETE_EXPORTS=${NOSP_X119_DISCRETE_EXPORTS_VALUE}
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x119_reflection_probe_choice PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x119_reflection_probe_choice PRIVATE "${X97_SRC}" "${NOSP_ROOT}/src/tools")
target_include_directories(nosp_x119_reflection_probe_choice SYSTEM PRIVATE
    "${NOSP_BUILD}/_deps/raylib-src/src")

target_link_libraries(nosp_x119_reflection_probe_choice PRIVATE
    "${NOSP_RAYLIB_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x119_reflection_probe_choice PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x119_reflection_probe_choice PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
