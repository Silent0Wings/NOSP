# Playground idea 111 (per-instance culling of many copies of one mesh): the CPU cull and instanced-draw tool, as a STANDALONE
# project. Plan: .ignore/implementation/plan_instance_culling.md, sections 3 and 4. DRAFT: not built, not run.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x111, and links the engine's already-built raylib in place. Only the raylib
# headers and library are used; no engine code is compiled or copied.
#
# Option NOSP_X111_DISCRETE_EXPORTS (default ON) compiles the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance
# exports into the exe. The driver reads them when the exe starts, so a build with the option OFF is a different binary.
cmake_minimum_required(VERSION 3.25)
project(nosp_x111_instance_culling LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x111_instance_culling links MSVC-built raylib; use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as the engine's libraries

option(NOSP_X111_DISCRETE_EXPORTS "Export the hybrid-graphics hints that ask the driver for the discrete GPU" ON)
if(NOSP_X111_DISCRETE_EXPORTS)
    set(NOSP_X111_DISCRETE_EXPORTS_VALUE 1)
else()
    set(NOSP_X111_DISCRETE_EXPORTS_VALUE 0)
endif()

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")

set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
if(NOT EXISTS "${NOSP_RAYLIB_LIB}")
    message(FATAL_ERROR "missing ${NOSP_RAYLIB_LIB}; build the engine first (cmake --build build --target nosp_structsel)")
endif()

add_executable(nosp_x111_instance_culling
    src/nosp_x111_instance_culling.cpp)

target_compile_definitions(nosp_x111_instance_culling PRIVATE
    GRAPHICS_API_OPENGL_33
    PLATFORM_DESKTOP
    NOSP_X111_DISCRETE_EXPORTS=${NOSP_X111_DISCRETE_EXPORTS_VALUE}
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x111_instance_culling PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x111_instance_culling PRIVATE "${NOSP_BUILD}/_deps/raylib-src/src")

target_link_libraries(nosp_x111_instance_culling PRIVATE
    "${NOSP_RAYLIB_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x111_instance_culling PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x111_instance_culling PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
