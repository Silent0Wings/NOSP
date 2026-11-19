# Playground idea 106 (a learned light list per screen tile): the CPU light-list timing tool, as a STANDALONE project.
# Plan: .ignore/implementation/plan_tiled_light_lists.md, sections 3 and 4.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x106. It links raylib (the hidden window, for the renderer string) only: the culling
# (x106_tiles) is this idea's own and uses no engine code. Idea 97's GL helper (x97_gl_timer, GlString only) and src/tools/
# PowerStatusWin.cpp are compiled in place by path, as idea 97 does. Include directories are idea 97's list.
cmake_minimum_required(VERSION 3.25)
project(nosp_x106_tiled_light_lists LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x106_tiled_light_lists needs the MSVC toolchain (raylib is linked from build/_deps)")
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
set(X97_SRC "${NOSP_ROOT}/playground/97_occlusion_pick_cost/cpp/src")

set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
if(NOT EXISTS "${NOSP_RAYLIB_LIB}")
    message(FATAL_ERROR "missing ${NOSP_RAYLIB_LIB}; build the engine first (cmake --build build --target nosp_structsel)")
endif()

# Idea 97's GL helper, compiled by path (never copied).
set(X97_SOURCES "${X97_SRC}/x97_gl_timer.cpp")
foreach(_src ${X97_SOURCES} "${X97_SRC}/x97_gl_timer.hpp")
    if(NOT EXISTS "${_src}")
        message(FATAL_ERROR "missing idea 97 source ${_src}")
    endif()
endforeach()

add_executable(nosp_x106_tiled_light_lists
    src/nosp_x106_tiled_light_lists.cpp
    src/x106_tiles.cpp
    ${X97_SOURCES}
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

target_compile_definitions(nosp_x106_tiled_light_lists PRIVATE
    GRAPHICS_API_OPENGL_33
    PLATFORM_DESKTOP
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x106_tiled_light_lists PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x106_tiled_light_lists PRIVATE "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools")
target_include_directories(nosp_x106_tiled_light_lists SYSTEM PRIVATE
    "${X97_SRC}"
    "${NOSP_ROOT}/external"
    "${NOSP_BUILD}/_deps/raylib-src/src")

target_link_libraries(nosp_x106_tiled_light_lists PRIVATE
    "${NOSP_RAYLIB_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x106_tiled_light_lists PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x106_tiled_light_lists PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
