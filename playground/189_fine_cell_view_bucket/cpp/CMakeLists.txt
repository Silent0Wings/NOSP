# Playground idea 189 (fine cells with fallback), stage 0 only: the fresh-ray check tool, as a STANDALONE project.
# Plan: .ignore/implementation/plan_189_fine_cell_view_bucket.md, section 3.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built
# by cpp/build_tool.bat into build-variants/x189, and links the engine's already-built libraries (build/nosp_core.lib,
# raylib, onnxruntime) in place. Idea 37's and idea 34's sources are compiled in place from their folders (read only).
# Defines, flags, includes and libraries follow idea 75's cpp/CMakeLists.txt.
cmake_minimum_required(VERSION 3.25)
project(nosp_x189_cells LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x189_cells links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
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
set(IDEA37 "${NOSP_ROOT}/playground/37_per_instance_view_bucket")
set(IDEA34 "${NOSP_ROOT}/playground/34_directional_scene_buckets")

set(NOSP_CORE_LIB "${NOSP_BUILD}/nosp_core.lib")
set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
foreach(_lib "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}")
    if(NOT EXISTS "${_lib}")
        message(FATAL_ERROR "missing ${_lib}; build the engine first (cmake --build build --target nosp_structsel)")
    endif()
endforeach()

# Idea 37's core sources (its library list, minus nothing) and the idea 34 sources they use. Compiled here, once.
set(PIVB_SOURCES
    ${IDEA37}/cpp/src/BucketBuilder.cpp
    ${IDEA37}/cpp/src/InstanceRef.cpp
    ${IDEA37}/cpp/src/PivbScene.cpp
    ${IDEA37}/cpp/src/TwoLevelTrace.cpp
    ${IDEA37}/cpp/src/VariantSelector.cpp
    ${IDEA37}/cpp/src/ViewTable.cpp
    ${IDEA37}/cpp/src/ViewWorkload.cpp)
set(DSB_SOURCES
    ${IDEA34}/cpp/src/DsbScene.cpp
    ${IDEA34}/cpp/src/FaceWorkload.cpp
    ${IDEA34}/cpp/src/DirectionalBuildParams.cpp
    ${IDEA34}/cpp/src/DirectionalTreeBuilder.cpp
    ${IDEA34}/cpp/src/SceneDescriptor.cpp
    ${IDEA34}/cpp/src/DsbScorer.cpp
    ${IDEA34}/cpp/src/DsbDatasetFile.cpp)

add_executable(nosp_x189_cells src/nosp_x189_cells.cpp ${PIVB_SOURCES} ${DSB_SOURCES})

target_compile_definitions(nosp_x189_cells PRIVATE
    GRAPHICS_API_OPENGL_33
    NOSP_ENABLE_ONNXRUNTIME=1
    PLATFORM_DESKTOP
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x189_cells PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x189_cells PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/src"
    "${NOSP_ROOT}/include"
    "${IDEA34}/cpp/include"
    "${IDEA37}/cpp/include")
target_include_directories(nosp_x189_cells SYSTEM PRIVATE
    "${NOSP_ROOT}/external"
    "${NOSP_ROOT}/external/Indexicon-Spatial-Library-main/indexes"
    "${NOSP_ROOT}/external/Octree/include"
    "${NOSP_ROOT}/external/Octree/single_include"
    "${NOSP_ROOT}/external/sparse_spatial_hash/include"
    "${NOSP_ROOT}/external/bvh/src"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x189_cells PRIVATE
    "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x189_cells PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x189_cells PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll through nosp_core.lib; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x189_cells POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x189_cells>")
endif()
