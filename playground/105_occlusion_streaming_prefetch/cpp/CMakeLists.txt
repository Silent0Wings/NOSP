# Playground idea 105 (predictive loading of tree nodes for scenes larger than GPU memory): the upload-time tool, as a
# STANDALONE project. Plan: .ignore/implementation/plan_occlusion_streaming_prefetch.md, sections 3 and 4. It is idea 100's
# tool reduced to the upload timing: it replays the simulation's upload schedule (glBufferSubData through raylib's rlgl).
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x105, and links the engine's already-built raylib library (build/_deps) in place.
# The tool needs no engine code and no idea 79 geometry: the schedule carries the bytes. src/tools/PowerStatusWin.cpp is
# compiled in place by path for the AC-power check, as idea 92 does.
#
# Option NOSP_X105_DISCRETE_EXPORTS (default ON) compiles the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance
# exports into the exe. The exports are read by the driver when the exe starts, so they cannot be switched off at run time.
# A build with the option OFF is a different binary; the run-time --no-discrete flag only records the request.
cmake_minimum_required(VERSION 3.25)
project(nosp_x105_prefetch LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x105_prefetch links the MSVC-built raylib library (build/_deps); use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as the engine's raylib build

option(NOSP_X105_DISCRETE_EXPORTS "Export the hybrid-graphics hints that ask the driver for the discrete GPU" ON)
if(NOSP_X105_DISCRETE_EXPORTS)
    set(NOSP_X105_DISCRETE_EXPORTS_VALUE 1)
else()
    set(NOSP_X105_DISCRETE_EXPORTS_VALUE 0)
endif()

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")

set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
if(NOT EXISTS "${NOSP_RAYLIB_LIB}")
    message(FATAL_ERROR "missing ${NOSP_RAYLIB_LIB}; build the engine first (cmake --build build --target nosp_structsel)")
endif()
if(NOT EXISTS "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")
    message(FATAL_ERROR "missing ${NOSP_ROOT}/src/tools/PowerStatusWin.cpp (the AC-power check)")
endif()

add_executable(nosp_x105_prefetch
    src/nosp_x105_prefetch.cpp
    src/x105_gl_sync.cpp
    src/x105_schedule.cpp
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

target_compile_definitions(nosp_x105_prefetch PRIVATE
    GRAPHICS_API_OPENGL_33
    PLATFORM_DESKTOP
    NOSP_X105_DISCRETE_EXPORTS=${NOSP_X105_DISCRETE_EXPORTS_VALUE}
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x105_prefetch PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x105_prefetch PRIVATE "${NOSP_ROOT}/src/tools")
target_include_directories(nosp_x105_prefetch SYSTEM PRIVATE
    "${NOSP_BUILD}/_deps/raylib-src/src")

target_link_libraries(nosp_x105_prefetch PRIVATE
    "${NOSP_RAYLIB_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x105_prefetch PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x105_prefetch PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
