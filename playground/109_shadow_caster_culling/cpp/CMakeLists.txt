# Playground idea 109 (shadow-caster culling learned from the light view): the shadow-pass timing tool, as a STANDALONE project.
# Plan: .ignore/implementation/plan_shadow_caster_culling.md, sections 3.6 and 4.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x109, and links the engine's already-built raylib in place. The GPU timer is idea
# 97's x97_gl_timer.cpp, compiled BY PATH from playground/97_occlusion_pick_cost/cpp/src, so it is identical to idea 97's.
# The AC-line check is the repository's src/tools/PowerStatusWin.cpp, compiled BY PATH. Idea 79's group code (topology and
# BuildGroups, the same grouping as its groups.csv) is compiled BY PATH from playground/79_.../cpp/src, as idea 100 does, and
# the engine core (nosp_core.lib: the OBJ loader) is linked. Nothing is copied. The labels mode uses the depth prepass and
# GL_SAMPLES_PASSED queries of this file.
#
# Option NOSP_X109_DISCRETE_EXPORTS (default ON) compiles the NvOptimusEnablement and AmdPowerXpressRequestHighPerformance
# exports into the exe. The exports are read by the driver when the exe starts, so they cannot be switched off at run time.
cmake_minimum_required(VERSION 3.25)
project(nosp_x109_shadow_caster_culling LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x109_shadow_caster_culling links MSVC-built raylib; use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as the engine

option(NOSP_X109_DISCRETE_EXPORTS "Export the hybrid-graphics hints that ask the driver for the discrete GPU" ON)
if(NOSP_X109_DISCRETE_EXPORTS)
    set(NOSP_X109_DISCRETE_EXPORTS_VALUE 1)
else()
    set(NOSP_X109_DISCRETE_EXPORTS_VALUE 0)
endif()

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")
set(X97_SRC "${NOSP_ROOT}/playground/97_occlusion_pick_cost/cpp/src")
set(NOSP_TOOLS_SRC "${NOSP_ROOT}/src/tools")
set(X79_SRC "${NOSP_ROOT}/playground/79_view_culled_imposter_buckets/cpp/src")

set(NOSP_CORE_LIB "${NOSP_BUILD}/nosp_core.lib")
set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
foreach(_lib "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}")
    if(NOT EXISTS "${_lib}")
        message(FATAL_ERROR "missing ${_lib}; build the engine first (cmake --build build --target nosp_structsel)")
    endif()
endforeach()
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
foreach(_src "${X97_SRC}/x97_gl_timer.cpp" "${X97_SRC}/x97_gl_timer.hpp" "${NOSP_TOOLS_SRC}/PowerStatusWin.cpp"
             "${NOSP_TOOLS_SRC}/PowerStatus.hpp")
    if(NOT EXISTS "${_src}")
        message(FATAL_ERROR "missing idea 97 timer source ${_src}")
    endif()
endforeach()

add_executable(nosp_x109_shadow_caster_culling
    src/nosp_x109_shadow_caster_culling.cpp
    "${X97_SRC}/x97_gl_timer.cpp"
    "${NOSP_TOOLS_SRC}/PowerStatusWin.cpp"
    ${X79_SOURCES})

target_compile_definitions(nosp_x109_shadow_caster_culling PRIVATE
    GRAPHICS_API_OPENGL_33
    PLATFORM_DESKTOP
    NOSP_X109_DISCRETE_EXPORTS=${NOSP_X109_DISCRETE_EXPORTS_VALUE}
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x109_shadow_caster_culling PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x109_shadow_caster_culling PRIVATE "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools")
target_include_directories(nosp_x109_shadow_caster_culling SYSTEM PRIVATE
    "${X97_SRC}"
    "${X79_SRC}"
    "${NOSP_ROOT}/external"
    "${NOSP_ROOT}/external/Indexicon-Spatial-Library-main/indexes"
    "${NOSP_ROOT}/external/Octree/include"
    "${NOSP_ROOT}/external/Octree/single_include"
    "${NOSP_ROOT}/external/sparse_spatial_hash/include"
    "${NOSP_ROOT}/external/bvh/src"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x109_shadow_caster_culling PRIVATE
    "${NOSP_CORE_LIB}" "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x109_shadow_caster_culling PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x109_shadow_caster_culling PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll through nosp_core.lib; keep a copy beside it so it starts.
if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll")
    add_custom_command(TARGET nosp_x109_shadow_caster_culling POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
                "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.dll" "$<TARGET_FILE_DIR:nosp_x109_shadow_caster_culling>")
endif()
