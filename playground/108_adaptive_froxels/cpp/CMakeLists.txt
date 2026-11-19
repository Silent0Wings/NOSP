# Playground idea 108 (adaptive froxel resolution per region from the camera position): the timing tool, as a STANDALONE
# project. Plan: .ignore/implementation/plan_adaptive_froxels.md, sections 3.2 and 3.4.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x108, and links the engine's already-built raylib in place. Engine code is not
# copied. Idea 97's GL timer (x97_gl_timer.cpp) is compiled BY PATH from playground/97_occlusion_pick_cost/cpp/src, as idea
# 97 compiles idea 79's sources by path; the GPU query entry points come from raylib's GLFW loader.
cmake_minimum_required(VERSION 3.25)
project(nosp_x108_adaptive_froxels LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x108_adaptive_froxels links MSVC-built raylib; use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as the engine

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

add_executable(nosp_x108_adaptive_froxels
    src/nosp_x108_adaptive_froxels.cpp
    "${X97_SRC}/x97_gl_timer.cpp"
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

target_compile_definitions(nosp_x108_adaptive_froxels PRIVATE
    GRAPHICS_API_OPENGL_33
    PLATFORM_DESKTOP
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x108_adaptive_froxels PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x108_adaptive_froxels PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src" "${NOSP_ROOT}/src/tools")
target_include_directories(nosp_x108_adaptive_froxels SYSTEM PRIVATE
    "${X97_SRC}"
    "${NOSP_ROOT}/external"
    "${NOSP_BUILD}/_deps/raylib-src/src")

target_link_libraries(nosp_x108_adaptive_froxels PRIVATE
    "${NOSP_RAYLIB_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x108_adaptive_froxels PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x108_adaptive_froxels PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
