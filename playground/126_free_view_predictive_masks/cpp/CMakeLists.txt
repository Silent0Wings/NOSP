# Playground idea 126 (free-view predictive cell masks with a bucket fallback): the GPU timing and labels tool, as a STANDALONE
# project. Plan: .ignore/implementation/plan_free_view_predictive_masks.md, sections 3 and 4. It is idea 121's one-mesh tool with
# its own GL helpers (x126_gl), the bucket and predictive arms, the mask network on the GPU (x126_gpu: compute shaders, the
# weights in a storage buffer, indirect draws), its CPU references (x126_net) and the phases profile.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x126, and links the engine's already-built libraries (build/nosp_core.lib,
# onnxruntime) in place.
#
# raylib: the engine's raylib.lib is built for OpenGL 3.3, and the compute passes need GL 4.3. So raylib's source (fetched by
# the engine into build/_deps/raylib-src, read only) is built HERE, at OPENGL_VERSION 4.3, into build-variants/x126/raylib43
# (as idea 123 does). Only this tool links it; nosp_core.lib's raylib calls resolve to it.
#
# ONNX Runtime stays linked for the netcheck mode only (the GPU network against the ONNX file, on the CPU, untimed). Engine code is not copied. Idea 79's topology sources (closed-component flags) are compiled BY PATH
# from playground/79_view_culled_imposter_buckets/cpp/src, as idea 121 does. src/tools/PowerStatusWin.cpp is compiled in place
# by path for the AC-power check.
#
# Option NOSP_X126_DISCRETE_EXPORTS (default ON) compiles the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance
# exports into the exe. The exports are read by the driver when the exe starts, so they cannot be switched off at run time.
cmake_minimum_required(VERSION 3.25)
project(nosp_x126_free_view LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x126_free_view links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as nosp_core.lib

option(NOSP_X126_DISCRETE_EXPORTS "Export the hybrid-graphics hints that ask the driver for the discrete GPU" ON)
if(NOSP_X126_DISCRETE_EXPORTS)
    set(NOSP_X126_DISCRETE_EXPORTS_VALUE 1)
else()
    set(NOSP_X126_DISCRETE_EXPORTS_VALUE 0)
endif()

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")
set(X79_SRC "${NOSP_ROOT}/playground/79_view_culled_imposter_buckets/cpp/src")

set(NOSP_CORE_LIB "${NOSP_BUILD}/nosp_core.lib")
set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
foreach(_lib "${NOSP_CORE_LIB}" "${NOSP_ORT_LIB}")
    if(NOT EXISTS "${_lib}")
        message(FATAL_ERROR "missing ${_lib}; build the engine first (cmake --build build --target nosp_structsel)")
    endif()
endforeach()

# raylib at OpenGL 4.3, from the engine's fetched source (read only). OPENGL_VERSION is raylib's option; it sets
# GRAPHICS_API_OPENGL_43 and asks GLFW for a 4.3 core context. The build tree is this tool's own (no engine file is written).
set(NOSP_RAYLIB_SRC "${NOSP_BUILD}/_deps/raylib-src")
if(NOT EXISTS "${NOSP_RAYLIB_SRC}/CMakeLists.txt")
    message(FATAL_ERROR "missing ${NOSP_RAYLIB_SRC}; configure the engine first so raylib is fetched")
endif()
set(OPENGL_VERSION "4.3" CACHE STRING "raylib OpenGL version of this tool (compute passes need 4.3)" FORCE)
set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
add_subdirectory("${NOSP_RAYLIB_SRC}" "${CMAKE_BINARY_DIR}/raylib43" EXCLUDE_FROM_ALL)

# Idea 79's bucket sources, compiled by path (never copied), as idea 121 does: the topology is what this tool uses.
set(X79_SOURCES
    "${X79_SRC}/x79_topology.cpp"
    "${X79_SRC}/x79_groups.cpp"
    "${X79_SRC}/x79_bucket.cpp"
    "${X79_SRC}/x79_removal.cpp")
foreach(_src ${X79_SOURCES} "${X79_SRC}/x79_contract.hpp")
    if(NOT EXISTS "${_src}")
        message(FATAL_ERROR "missing idea 79 source ${_src}")
    endif()
endforeach()

add_executable(nosp_x126_free_view
    src/nosp_x126_free_view.cpp
    src/x126_core.cpp
    src/x126_gl.cpp
    src/x126_gpu.cpp
    src/x126_net.cpp
    ${X79_SOURCES}
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

target_compile_definitions(nosp_x126_free_view PRIVATE
    GRAPHICS_API_OPENGL_43
    NOSP_ENABLE_ONNXRUNTIME=1
    PLATFORM_DESKTOP
    NOSP_X126_DISCRETE_EXPORTS=${NOSP_X126_DISCRETE_EXPORTS_VALUE}
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x126_free_view PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x126_free_view PRIVATE "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools" "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_include_directories(nosp_x126_free_view SYSTEM PRIVATE
    "${X79_SRC}"
    "${NOSP_ROOT}/external"
    "${NOSP_ROOT}/external/Indexicon-Spatial-Library-main/indexes"
    "${NOSP_ROOT}/external/Octree/include"
    "${NOSP_ROOT}/external/Octree/single_include"
    "${NOSP_ROOT}/external/sparse_spatial_hash/include"
    "${NOSP_ROOT}/external/bvh/src"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x126_free_view PRIVATE
    "${NOSP_CORE_LIB}" raylib "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x126_free_view PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x126_free_view PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll through nosp_core.lib; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x126_free_view POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x126_free_view>")
endif()
