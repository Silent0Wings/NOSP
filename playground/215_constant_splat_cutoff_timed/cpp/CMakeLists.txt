# Playground idea 215 (constant splat cutoff, timed): the timing tool, as a STANDALONE project.
# Plan: .ignore/implementation/plan_215_constant_splat_cutoff_timed.md (section 3, item 1).
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built
# by cpp/build_tool.bat into build-variants/x215, and links the engine's already-built libraries (build/nosp_core.lib,
# raylib, onnxruntime) in place, as idea 197's count tool does. The engine's own CPU rasterizer (the parity reference)
# comes from nosp_core.lib; the timed copy is src/x215_raster.cpp. Defines, flags, includes and libraries follow idea
# 197's cpp/CMakeLists.txt, which follows idea 72's.
cmake_minimum_required(VERSION 3.25)
project(nosp_x215_splat_timed LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x215_splat_timed links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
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

add_executable(nosp_x215_splat_timed
    src/nosp_x215_splat_timed.cpp
    src/x215_raster.cpp)

target_compile_definitions(nosp_x215_splat_timed PRIVATE
    GRAPHICS_API_OPENGL_33
    NOSP_ENABLE_ONNXRUNTIME=1
    PLATFORM_DESKTOP
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x215_splat_timed PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x215_splat_timed PRIVATE "${NOSP_ROOT}/include" "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_include_directories(nosp_x215_splat_timed SYSTEM PRIVATE
    "${NOSP_ROOT}/external"
    "${NOSP_ROOT}/external/Indexicon-Spatial-Library-main/indexes"
    "${NOSP_ROOT}/external/Octree/include"
    "${NOSP_ROOT}/external/Octree/single_include"
    "${NOSP_ROOT}/external/sparse_spatial_hash/include"
    "${NOSP_ROOT}/external/bvh/src"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x215_splat_timed PRIVATE
    "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x215_splat_timed PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x215_splat_timed PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll through nosp_core.lib; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x215_splat_timed POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x215_splat_timed>")
endif()
