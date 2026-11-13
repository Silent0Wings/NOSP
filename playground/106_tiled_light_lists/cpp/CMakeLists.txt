# Playground idea 106 (a learned light list per screen tile): the CPU light-list timing tool, as a STANDALONE project.
# Plan: .ignore/implementation/plan_tiled_light_lists.md, sections 3 and 4.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x106, and links the engine's already-built libraries (build/nosp_core.lib, raylib,
# onnxruntime) in place. Engine code is not copied. Idea 97's GL helper (x97_gl_timer, GlString only) and src/tools/
# PowerStatusWin.cpp are compiled in place by path, as idea 97 does; the culling (x106_tiles) is this idea's own.
cmake_minimum_required(VERSION 3.25)
project(nosp_x106_tiled_light_lists LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x106_tiled_light_lists links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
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

set(NOSP_CORE_LIB "${NOSP_BUILD}/nosp_core.lib")
set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
foreach(_lib "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}")
    if(NOT EXISTS "${_lib}")
        message(FATAL_ERROR "missing ${_lib}; build the engine first (cmake --build build --target nosp_structsel)")
    endif()
endforeach()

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
    NOSP_ENABLE_ONNXRUNTIME=1
    PLATFORM_DESKTOP
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x106_tiled_light_lists PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x106_tiled_light_lists PRIVATE "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools")
target_include_directories(nosp_x106_tiled_light_lists SYSTEM PRIVATE
    "${X97_SRC}"
    "${NOSP_ROOT}/external"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x106_tiled_light_lists PRIVATE
    "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x106_tiled_light_lists PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x106_tiled_light_lists PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll through nosp_core.lib; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x106_tiled_light_lists POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x106_tiled_light_lists>")
endif()
