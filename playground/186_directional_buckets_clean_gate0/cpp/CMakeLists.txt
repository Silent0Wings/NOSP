# Playground idea 186 (clean Gate 0 retry of idea 34): the gate tool, as a STANDALONE project. Plan:
# .ignore/implementation/plan_186_directional_buckets_clean_gate0.md. Built by cpp/build_tool.bat into
# build-variants/x186; never pulled in from the root CMakeLists.txt, never writes to build/bin.
# It links the engine's already-built libraries in place (build/nosp_core.lib, as idea 156 does) and compiles
# five of idea 34's sources in place, read only. Idea 34's DirectionalTreeBuilder.cpp is NOT compiled: its
# replacement with the two free settings is cpp/src/x186_builder.hpp.
cmake_minimum_required(VERSION 3.25)
project(nosp_x186_dsb_gate0 LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x186_dsb_gate0 links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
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
set(IDEA34 "${NOSP_ROOT}/playground/34_directional_scene_buckets")

set(NOSP_CORE_LIB "${NOSP_BUILD}/nosp_core.lib")
set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
foreach(_lib "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}")
    if(NOT EXISTS "${_lib}")
        message(FATAL_ERROR "missing ${_lib}; build the engine first (cmake --build build --target nosp_core)")
    endif()
endforeach()

# Idea 34's sources used unchanged (read only). Not used: DirectionalTreeBuilder.cpp (replaced by x186_builder.hpp),
# SceneDescriptor.cpp and DsbBucketRuntime/DsbSceneStart (no descriptor, no runtime in the gate).
set(X34_SOURCES
    "${IDEA34}/cpp/src/DsbScene.cpp"
    "${IDEA34}/cpp/src/FaceWorkload.cpp"
    "${IDEA34}/cpp/src/DirectionalBuildParams.cpp"
    "${IDEA34}/cpp/src/DsbScorer.cpp"
    "${IDEA34}/cpp/src/DsbDatasetFile.cpp")

add_executable(nosp_x186_dsb_gate0
    src/nosp_x186_dsb_gate0.cpp
    ${X34_SOURCES})

target_compile_definitions(nosp_x186_dsb_gate0 PRIVATE
    GRAPHICS_API_OPENGL_33
    NOSP_ENABLE_ONNXRUNTIME=1
    PLATFORM_DESKTOP
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x186_dsb_gate0 PRIVATE /EHsc /O2 /Ob2 /Zc:inline /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x186_dsb_gate0 PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/src"
    "${IDEA34}/cpp/include"
    "${NOSP_ROOT}/include")
target_include_directories(nosp_x186_dsb_gate0 SYSTEM PRIVATE
    "${NOSP_ROOT}/external"
    "${NOSP_ROOT}/external/Indexicon-Spatial-Library-main/indexes"
    "${NOSP_ROOT}/external/Octree/include"
    "${NOSP_ROOT}/external/Octree/single_include"
    "${NOSP_ROOT}/external/sparse_spatial_hash/include"
    "${NOSP_ROOT}/external/bvh/src"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x186_dsb_gate0 PRIVATE
    "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x186_dsb_gate0 PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x186_dsb_gate0 PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x186_dsb_gate0 POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x186_dsb_gate0>")
endif()
