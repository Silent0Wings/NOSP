# Playground idea 90 (idea 75's per-view root split over tinybvh's 8-wide tree): the wall-clock timer, as a STANDALONE project.
# Plan: .ignore/implementation/plan_root_split_wide_tree.md section 5.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and
# built by cpp/build_tool.bat into build-variants/x90, and links the engine's already-built libraries
# (build/nosp_core.lib, raylib, onnxruntime) in place. Engine code is not copied. Defines, flags, includes and
# libraries follow idea 86's cpp/CMakeLists.txt. src/tools/PowerStatusWin.cpp is compiled in place by path for the
# AC-power check.
#
# tinybvh (external/tinybvh, version 1.9.0) is compiled in ONE translation unit, src/x90_tinybvh.cpp, with /arch:AVX2
# so that BVH8_CPU exists. Nothing else includes tiny_bvh.h. Link risk: build/nosp_core.lib also contains a tinybvh
# implementation (src/spatial/TinyBVHImpl.cpp, without AVX2), so a duplicate-symbol link error (LNK2005) against that
# library is possible. The orchestrator resolves it at link time; this file does not hide it.
cmake_minimum_required(VERSION 3.25)
project(nosp_x90_split_timer LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x90_split_timer links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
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

add_executable(nosp_x90_split_timer
    src/nosp_x90_split_timer.cpp
    src/x90_tinybvh.cpp
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

# The only file that sees AVX2 (BVH_USEAVX2 is defined by tiny_bvh.h when __AVX2__ is set).
set_source_files_properties("${CMAKE_CURRENT_SOURCE_DIR}/src/x90_tinybvh.cpp" PROPERTIES COMPILE_OPTIONS "/arch:AVX2")

target_compile_definitions(nosp_x90_split_timer PRIVATE
    GRAPHICS_API_OPENGL_33
    NOSP_ENABLE_ONNXRUNTIME=1
    PLATFORM_DESKTOP
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x90_split_timer PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x90_split_timer PRIVATE "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools"
    "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_include_directories(nosp_x90_split_timer SYSTEM PRIVATE
    "${NOSP_ROOT}/external"
    "${NOSP_ROOT}/external/tinybvh"
    "${NOSP_ROOT}/external/Indexicon-Spatial-Library-main/indexes"
    "${NOSP_ROOT}/external/Octree/include"
    "${NOSP_ROOT}/external/Octree/single_include"
    "${NOSP_ROOT}/external/sparse_spatial_hash/include"
    "${NOSP_ROOT}/external/bvh/src"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x90_split_timer PRIVATE
    "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x90_split_timer PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x90_split_timer PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll through nosp_core.lib; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x90_split_timer POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x90_split_timer>")
endif()
