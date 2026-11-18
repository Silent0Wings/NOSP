# Playground idea 155 (idea 122's pooled mask alone, against the whole mesh): the GPU draw-time tool, as a STANDALONE project.
# Plan: .ignore/implementation/plan_pooled_mask_vs_whole_mesh.md, section 4. Idea 122's one-mesh tool without any network:
# the pooled region masks with cached draw ranges, the fixed mask of idea 125, and a GPU cull arm (one compute pass, an
# indirect multi-draw; the GL helpers are idea 123's, copied).
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x155, and links the engine's already-built libraries (build/nosp_core.lib, onnxruntime)
# in place. Engine code is not copied. The tool itself runs no network; onnxruntime is linked only because nosp_core.lib
# imports it.
#
# raylib: the engine's raylib.lib is built for OpenGL 3.3, and the GPU cull arm needs GL 4.3. So raylib's source (fetched by
# the engine into build/_deps/raylib-src, read only) is built HERE, at OPENGL_VERSION 4.3, into build-variants/x155/raylib43,
# as idea 123 does. Idea 79's topology and groups sources are compiled BY PATH from
# playground/79_view_culled_imposter_buckets/cpp/src. src/tools/PowerStatusWin.cpp is compiled in place for the AC-power check.
#
# Option NOSP_X155_DISCRETE_EXPORTS (default ON) compiles the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance
# exports into the exe. The exports are read by the driver when the exe starts, so they cannot be switched off at run time.
cmake_minimum_required(VERSION 3.25)
project(nosp_x155_pooled_whole LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x155_pooled_whole links MSVC-built libraries (build/nosp_core.lib); use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as nosp_core.lib

option(NOSP_X155_DISCRETE_EXPORTS "Export the hybrid-graphics hints that ask the driver for the discrete GPU" ON)
if(NOSP_X155_DISCRETE_EXPORTS)
    set(NOSP_X155_DISCRETE_EXPORTS_VALUE 1)
else()
    set(NOSP_X155_DISCRETE_EXPORTS_VALUE 0)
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
set(OPENGL_VERSION "4.3" CACHE STRING "raylib OpenGL version of this tool (GPU cull arm needs 4.3)" FORCE)
set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
add_subdirectory("${NOSP_RAYLIB_SRC}" "${CMAKE_BINARY_DIR}/raylib43" EXCLUDE_FROM_ALL)

# Idea 79's topology, groups and removal sources, compiled by path (never copied).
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

add_executable(nosp_x155_pooled_whole
    src/nosp_x155_pooled_whole.cpp
    src/x155_gl.cpp
    src/x155_pool.cpp
    ${X79_SOURCES}
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

target_compile_definitions(nosp_x155_pooled_whole PRIVATE
    GRAPHICS_API_OPENGL_43
    NOSP_ENABLE_ONNXRUNTIME=1
    PLATFORM_DESKTOP
    NOSP_X155_DISCRETE_EXPORTS=${NOSP_X155_DISCRETE_EXPORTS_VALUE}
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x155_pooled_whole PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x155_pooled_whole PRIVATE
    "${CMAKE_CURRENT_SOURCE_DIR}/src"
    "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools")
target_include_directories(nosp_x155_pooled_whole SYSTEM PRIVATE
    "${X79_SRC}"
    "${NOSP_ROOT}/external"
    "${NOSP_ROOT}/external/Indexicon-Spatial-Library-main/indexes"
    "${NOSP_ROOT}/external/Octree/include"
    "${NOSP_ROOT}/external/Octree/single_include"
    "${NOSP_ROOT}/external/sparse_spatial_hash/include"
    "${NOSP_ROOT}/external/bvh/src"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x155_pooled_whole PRIVATE
    "${NOSP_CORE_LIB}" raylib "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x155_pooled_whole PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x155_pooled_whole PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll through nosp_core.lib; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x155_pooled_whole POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x155_pooled_whole>")
endif()
