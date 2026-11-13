# Playground idea 107 (learned depth slicing of the camera-aligned light clusters): the CPU binning-time tool, as a
# STANDALONE project. It times the clustered binning of one view (lights into slices x tiles) on one thread, for each arm
# of the plan CSV (fixed logarithmic slices, or the learned gamma), and counts light tests, empty and overfull clusters.
# Plan: .ignore/implementation/plan_clustered_depth_slices.md, sections 3.5 and 4.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x107, and links the engine's already-built raylib in place (the window is only
# for the renderer name in the header). Engine code is not copied; src/tools/PowerStatusWin.cpp is compiled in place by
# path for the AC-power check, as idea 97 does.
#
# Option NOSP_X107_DISCRETE_EXPORTS (default ON) compiles the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance
# exports into the exe, as idea 97. The driver reads them when the exe starts, so a build with the option OFF is a
# different binary.
cmake_minimum_required(VERSION 3.25)
project(nosp_x107_clustered_depth_slices LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x107_clustered_depth_slices links the MSVC-built raylib; use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as the engine's raylib

option(NOSP_X107_DISCRETE_EXPORTS "Export the hybrid-graphics hints that ask the driver for the discrete GPU" ON)
if(NOSP_X107_DISCRETE_EXPORTS)
    set(NOSP_X107_DISCRETE_EXPORTS_VALUE 1)
else()
    set(NOSP_X107_DISCRETE_EXPORTS_VALUE 0)
endif()

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")

set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
if(NOT EXISTS "${NOSP_RAYLIB_LIB}")
    message(FATAL_ERROR "missing ${NOSP_RAYLIB_LIB}; build the engine first (cmake --build build --target nosp_structsel)")
endif()

set(POWER_SRC "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")
if(NOT EXISTS "${POWER_SRC}")
    message(FATAL_ERROR "missing ${POWER_SRC}")
endif()

add_executable(nosp_x107_clustered_depth_slices
    src/nosp_x107_clustered_depth_slices.cpp
    src/x107_binning.cpp
    ${POWER_SRC})

target_compile_definitions(nosp_x107_clustered_depth_slices PRIVATE
    GRAPHICS_API_OPENGL_33
    PLATFORM_DESKTOP
    NOSP_X107_DISCRETE_EXPORTS=${NOSP_X107_DISCRETE_EXPORTS_VALUE}
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x107_clustered_depth_slices PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x107_clustered_depth_slices PRIVATE "${NOSP_ROOT}/src/tools" "${NOSP_ROOT}/include")
target_include_directories(nosp_x107_clustered_depth_slices SYSTEM PRIVATE
    "${NOSP_BUILD}/_deps/raylib-src/src")

target_link_libraries(nosp_x107_clustered_depth_slices PRIVATE
    "${NOSP_RAYLIB_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x107_clustered_depth_slices PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x107_clustered_depth_slices PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
