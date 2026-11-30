# Playground idea 230 (splat cells and a per-view stop level on top of winner 220): the scene tool, as a STANDALONE
# project.
# Plan: .ignore/implementation/plan_230_splat_cells_view_stop.md.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built
# by cpp/build_tool.bat into build-variants/x233, and links the engine's already-built libraries (build/nosp_core.lib,
# raylib, onnxruntime) in place, as idea 219's tool does. The engine's own CPU rasterizer (the parity reference) comes
# from nosp_core.lib; the timed copy is src/x233_raster.cpp (copied from idea 219's and extended); the cell builder is
# src/x233_cells.cpp, the policy reader and scorer src/x233_policy.cpp, the .ksplat reader src/x233_ksplat.cpp.
# Defines, flags, includes and libraries follow idea 219's cpp/CMakeLists.txt.
cmake_minimum_required(VERSION 3.25)
project(nosp_x233_splat_knobs LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x233_splat_knobs links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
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
set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
foreach(_lib "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}")
    if(NOT EXISTS "${_lib}")
        message(FATAL_ERROR "missing ${_lib}; build the engine first (cmake --build build --target nosp_structsel)")
    endif()
endforeach()

add_executable(nosp_x233_splat_knobs
    src/nosp_x233_splat_knobs.cpp
    src/x233_raster.cpp
    src/x233_ksplat.cpp
    src/x233_cells.cpp
    src/x233_policy.cpp
    src/x233_knobs.cpp)

target_compile_definitions(nosp_x233_splat_knobs PRIVATE
    GRAPHICS_API_OPENGL_33
    NOSP_ENABLE_ONNXRUNTIME=1
    PLATFORM_DESKTOP
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x233_splat_knobs PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x233_splat_knobs PRIVATE "${NOSP_ROOT}/include" "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_include_directories(nosp_x233_splat_knobs SYSTEM PRIVATE
    "${NOSP_ROOT}/external"
    "${NOSP_ROOT}/external/Indexicon-Spatial-Library-main/indexes"
    "${NOSP_ROOT}/external/Octree/include"
    "${NOSP_ROOT}/external/Octree/single_include"
    "${NOSP_ROOT}/external/sparse_spatial_hash/include"
    "${NOSP_ROOT}/external/bvh/src"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x233_splat_knobs PRIVATE
    "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x233_splat_knobs PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x233_splat_knobs PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll through nosp_core.lib; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x233_splat_knobs POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x233_splat_knobs>")
endif()
