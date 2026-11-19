# Playground idea 110 (learned batching of tree nodes per camera region): the frame-cost tool, as a STANDALONE project. One
# int32 batch file per arm; one draw call per batch. Plan: .ignore/implementation/plan_learned_node_batching.md, sections 3.3
# and 3.4 (REDESIGNED 2026-11-13).
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x110, and links the engine's already-built libraries (build/nosp_core.lib, raylib)
# in place. Engine code is not copied. Idea 79's topology and group sources are compiled BY PATH (the grouping rule of the
# groups.csv the flow reads), and idea 97's GL timer is compiled by path too. src/tools/PowerStatusWin.cpp is compiled in place
# for the AC check. The batch tables need no ONNX runtime: the network runs in the flow, not here.
#
# Option NOSP_X110_DISCRETE_EXPORTS (default ON) compiles the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance
# exports into the exe; the driver reads them when the exe starts, so a build with the option OFF is a different binary.
cmake_minimum_required(VERSION 3.25)
project(nosp_x110_learned_node_batching LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x110_learned_node_batching links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as nosp_core.lib

option(NOSP_X110_DISCRETE_EXPORTS "Export the hybrid-graphics hints that ask the driver for the discrete GPU" ON)
if(NOSP_X110_DISCRETE_EXPORTS)
    set(NOSP_X110_DISCRETE_EXPORTS_VALUE 1)
else()
    set(NOSP_X110_DISCRETE_EXPORTS_VALUE 0)
endif()

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")
set(X79_SRC "${NOSP_ROOT}/playground/79_view_culled_imposter_buckets/cpp/src")
set(X97_SRC "${NOSP_ROOT}/playground/97_occlusion_pick_cost/cpp/src")

set(NOSP_CORE_LIB "${NOSP_BUILD}/nosp_core.lib")
set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
foreach(_lib "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}")
    if(NOT EXISTS "${_lib}")
        message(FATAL_ERROR "missing ${_lib}; build the engine first (cmake --build build --target nosp_structsel)")
    endif()
endforeach()

# Idea 79's topology and grouping sources, compiled by path (never copied).
set(X79_SOURCES
    "${X79_SRC}/x79_topology.cpp"
    "${X79_SRC}/x79_groups.cpp")
foreach(_src ${X79_SOURCES} "${X79_SRC}/x79_contract.hpp" "${X97_SRC}/x97_gl_timer.cpp" "${X97_SRC}/x97_gl_timer.hpp")
    if(NOT EXISTS "${_src}")
        message(FATAL_ERROR "missing source ${_src}")
    endif()
endforeach()

add_executable(nosp_x110_learned_node_batching
    src/nosp_x110_learned_node_batching.cpp
    src/x110_batches.cpp
    "${X97_SRC}/x97_gl_timer.cpp"
    ${X79_SOURCES}
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

target_compile_definitions(nosp_x110_learned_node_batching PRIVATE
    GRAPHICS_API_OPENGL_33
    PLATFORM_DESKTOP
    NOSP_X110_DISCRETE_EXPORTS=${NOSP_X110_DISCRETE_EXPORTS_VALUE}
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x110_learned_node_batching PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x110_learned_node_batching PRIVATE "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools" "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_include_directories(nosp_x110_learned_node_batching SYSTEM PRIVATE
    "${X79_SRC}"
    "${X97_SRC}"
    "${NOSP_ROOT}/external"
    "${NOSP_ROOT}/external/Indexicon-Spatial-Library-main/indexes"
    "${NOSP_ROOT}/external/Octree/include"
    "${NOSP_ROOT}/external/Octree/single_include"
    "${NOSP_ROOT}/external/sparse_spatial_hash/include"
    "${NOSP_ROOT}/external/bvh/src"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    )

target_link_libraries(nosp_x110_learned_node_batching PRIVATE
    "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x110_learned_node_batching PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x110_learned_node_batching PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
