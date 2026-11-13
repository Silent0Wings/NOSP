# Playground idea 115 (gameplay raycasts that reuse idea 103's subtree skip): the CPU line-of-sight timer, as a STANDALONE
# project. Plan: .ignore/implementation/plan_gameplay_ray_skip.md, sections 3 and 4. It is idea 103's tool with the ray set
# replaced by gameplay segments; no window, GL context or discrete-GPU export is built.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x115, and links the engine's already-built libraries (build/nosp_core.lib, raylib,
# onnxruntime) in place. Engine code is not copied. Idea 79's topology, groups and removal sources are compiled BY PATH from
# playground/79_view_culled_imposter_buckets/cpp/src, and idea 103's tinybvh translation unit BY PATH from
# playground/103_occlusion_ray_subtree_skip/cpp/src, so the groups, the removals and the BVH8_CPU walk are identical to
# idea 79's and idea 103's. src/tools/PowerStatusWin.cpp is compiled in place by path for the AC-power check, as idea 103 does.
#
# tinybvh is compiled in ONE translation unit, idea 103's x103_tinybvh.cpp, with /arch:AVX2 so that BVH8_CPU exists. Nothing
# else includes tiny_bvh.h. Link risk: build/nosp_core.lib also contains a tinybvh implementation (without AVX2), so a
# duplicate-symbol link error (LNK2005) against that library is possible, as idea 86 notes. The orchestrator resolves it at
# link time; this file does not hide it.
cmake_minimum_required(VERSION 3.25)
project(nosp_x115_gameplay_ray_skip LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x115_gameplay_ray_skip links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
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
set(X79_SRC "${NOSP_ROOT}/playground/79_view_culled_imposter_buckets/cpp/src")
set(X103_SRC "${NOSP_ROOT}/playground/103_occlusion_ray_subtree_skip/cpp/src")

set(NOSP_CORE_LIB "${NOSP_BUILD}/nosp_core.lib")
set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
foreach(_lib "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}")
    if(NOT EXISTS "${_lib}")
        message(FATAL_ERROR "missing ${_lib}; build the engine first (cmake --build build --target nosp_structsel)")
    endif()
endforeach()

# Idea 79's topology, groups and removal sources, compiled by path (never copied).
set(X79_SOURCES
    "${X79_SRC}/x79_topology.cpp"
    "${X79_SRC}/x79_groups.cpp"
    "${X79_SRC}/x79_removal.cpp")
foreach(_src ${X79_SOURCES} "${X79_SRC}/x79_contract.hpp")
    if(NOT EXISTS "${_src}")
        message(FATAL_ERROR "missing idea 79 source ${_src}")
    endif()
endforeach()

# Idea 103's tinybvh translation unit and header, compiled by path (never copied).
set(X103_TINYBVH_SOURCE "${X103_SRC}/x103_tinybvh.cpp")
foreach(_src "${X103_TINYBVH_SOURCE}" "${X103_SRC}/x103_tinybvh.hpp")
    if(NOT EXISTS "${_src}")
        message(FATAL_ERROR "missing idea 103 source ${_src}")
    endif()
endforeach()

add_executable(nosp_x115_gameplay_ray_skip
    src/nosp_x115_gameplay_ray_skip.cpp
    ${X103_TINYBVH_SOURCE}
    ${X79_SOURCES}
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

# The only translation unit that sees AVX2 (BVH_USEAVX2 is defined by tiny_bvh.h when __AVX2__ is set).
set_source_files_properties("${X103_TINYBVH_SOURCE}" PROPERTIES COMPILE_OPTIONS "/arch:AVX2")

target_compile_definitions(nosp_x115_gameplay_ray_skip PRIVATE
    GRAPHICS_API_OPENGL_33
    NOSP_ENABLE_ONNXRUNTIME=1
    PLATFORM_DESKTOP
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x115_gameplay_ray_skip PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x115_gameplay_ray_skip PRIVATE "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools"
    "${X103_SRC}")
target_include_directories(nosp_x115_gameplay_ray_skip SYSTEM PRIVATE
    "${X79_SRC}"
    "${NOSP_ROOT}/external"
    "${NOSP_ROOT}/external/tinybvh"
    "${NOSP_ROOT}/external/Indexicon-Spatial-Library-main/indexes"
    "${NOSP_ROOT}/external/Octree/include"
    "${NOSP_ROOT}/external/Octree/single_include"
    "${NOSP_ROOT}/external/sparse_spatial_hash/include"
    "${NOSP_ROOT}/external/bvh/src"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x115_gameplay_ray_skip PRIVATE
    "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x115_gameplay_ray_skip PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x115_gameplay_ray_skip PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll through nosp_core.lib; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x115_gameplay_ray_skip POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x115_gameplay_ray_skip>")
endif()
