# Playground idea 101 (learned skipping of GPU occlusion queries): the GPU pass-time tool, as a STANDALONE project.
# Plan: .ignore/implementation/plan_occlusion_query_skip.md, sections 3 and 4. It is idea 100's tool with the
# allquery and learned arms, the occlusion walk and the kept-groups draw.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x101, and links the engine's already-built libraries (build/nosp_core.lib, raylib,
# onnxruntime) in place. Engine code is not copied. Idea 79's topology and group sources are compiled BY PATH from
# playground/79_view_culled_imposter_buckets/cpp/src, so the groups are identical to idea 79's.
# src/tools/PowerStatusWin.cpp is compiled in place by path for the AC-power check, as idea 80 does.
#
# Option NOSP_X101_DISCRETE_EXPORTS (default ON) compiles the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance
# exports into the exe. The exports are read by the driver when the exe starts, so they cannot be switched off at run time.
# A build with the option OFF is a different binary; the run-time --no-discrete flag only records the request.
cmake_minimum_required(VERSION 3.25)
project(nosp_x101_query_skip LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x101_query_skip links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as nosp_core.lib

option(NOSP_X101_DISCRETE_EXPORTS "Export the hybrid-graphics hints that ask the driver for the discrete GPU" ON)
if(NOSP_X101_DISCRETE_EXPORTS)
    set(NOSP_X101_DISCRETE_EXPORTS_VALUE 1)
else()
    set(NOSP_X101_DISCRETE_EXPORTS_VALUE 0)
endif()

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")
set(X79_SRC "${NOSP_ROOT}/playground/79_view_culled_imposter_buckets/cpp/src")

set(NOSP_CORE_LIB "${NOSP_BUILD}/nosp_core.lib")
set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
foreach(_lib "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}")
    if(NOT EXISTS "${_lib}")
        message(FATAL_ERROR "missing ${_lib}; build the engine first (cmake --build build --target nosp_structsel)")
    endif()
endforeach()

# Idea 79's topology and group sources, compiled by path (never copied). BuildGroups needs the topology; the bucket and
# removal sources are not used by this tool and are not compiled.
set(X79_SOURCES
    "${X79_SRC}/x79_topology.cpp"
    "${X79_SRC}/x79_groups.cpp")
foreach(_src ${X79_SOURCES} "${X79_SRC}/x79_contract.hpp")
    if(NOT EXISTS "${_src}")
        message(FATAL_ERROR "missing idea 79 source ${_src}")
    endif()
endforeach()

add_executable(nosp_x101_query_skip
    src/nosp_x101_query_skip.cpp
    src/x101_gl_timer.cpp
    src/x101_tree.cpp
    ${X79_SOURCES}
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

target_compile_definitions(nosp_x101_query_skip PRIVATE
    GRAPHICS_API_OPENGL_33
    NOSP_ENABLE_ONNXRUNTIME=1
    PLATFORM_DESKTOP
    NOSP_X101_DISCRETE_EXPORTS=${NOSP_X101_DISCRETE_EXPORTS_VALUE}
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x101_query_skip PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x101_query_skip PRIVATE "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools")
target_include_directories(nosp_x101_query_skip SYSTEM PRIVATE
    "${X79_SRC}"
    "${NOSP_ROOT}/external"
    "${NOSP_ROOT}/external/Indexicon-Spatial-Library-main/indexes"
    "${NOSP_ROOT}/external/Octree/include"
    "${NOSP_ROOT}/external/Octree/single_include"
    "${NOSP_ROOT}/external/sparse_spatial_hash/include"
    "${NOSP_ROOT}/external/bvh/src"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x101_query_skip PRIVATE
    "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x101_query_skip PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x101_query_skip PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll through nosp_core.lib; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x101_query_skip POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x101_query_skip>")
endif()
