# Playground idea 164 (idea 148 with a wide pose table): the CPU timing tool, as a STANDALONE project.
# Plan: .ignore/implementation/plan_tiled_lights_wide_pose_table.md.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x164. Compiled BY PATH, never copied: idea 106's tile frusta and brute-force cull
# (x106_tiles.cpp), idea 97's GL string helper (x97_gl_timer, GlString only) and src/tools/PowerStatusWin.cpp. Linked in
# place: raylib (the hidden window, the renderer string and the hand-off buffers through rlgl). No network, no ONNX Runtime.
#
# No /arch flag: the binned build's AVX2 path is written with intrinsics (mul and add only, no FMA) and chosen at run time
# (cpuid), so its sums are bit for bit the scalar path's and idea 106's.
cmake_minimum_required(VERSION 3.25)
project(nosp_x164_wide_pose_table LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x164_wide_pose_table needs the MSVC toolchain (raylib is linked from build/_deps)")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")

# Hybrid-graphics hints (idea 146's pattern): the exe exports them so Windows gives it the discrete GPU.
option(NOSP_X164_DISCRETE_EXPORTS "Export the hybrid-graphics hints that ask the driver for the discrete GPU" ON)
if(NOSP_X164_DISCRETE_EXPORTS)
    set(NOSP_X164_DISCRETE_EXPORTS_VALUE 1)
else()
    set(NOSP_X164_DISCRETE_EXPORTS_VALUE 0)
endif()

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")
set(X97_SRC "${NOSP_ROOT}/playground/97_occlusion_pick_cost/cpp/src")
set(X106_SRC "${NOSP_ROOT}/playground/106_tiled_light_lists/cpp/src")

set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
if(NOT EXISTS "${NOSP_RAYLIB_LIB}")
    message(FATAL_ERROR "missing ${NOSP_RAYLIB_LIB}; build the engine first (cmake --build build --target nosp_structsel)")
endif()

set(X_SOURCES "${X97_SRC}/x97_gl_timer.cpp" "${X106_SRC}/x106_tiles.cpp")
foreach(_src ${X_SOURCES} "${X97_SRC}/x97_gl_timer.hpp" "${X106_SRC}/x106_tiles.hpp")
    if(NOT EXISTS "${_src}")
        message(FATAL_ERROR "missing source ${_src}")
    endif()
endforeach()

add_executable(nosp_x164_wide_pose_table
    src/nosp_x164_wide_pose_table.cpp
    src/x164_table.cpp
    ${X_SOURCES}
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

target_compile_definitions(nosp_x164_wide_pose_table PRIVATE
    GRAPHICS_API_OPENGL_33
    PLATFORM_DESKTOP
    NOSP_X164_DISCRETE_EXPORTS=${NOSP_X164_DISCRETE_EXPORTS_VALUE}
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x164_wide_pose_table PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0 /fp:precise)

target_include_directories(nosp_x164_wide_pose_table PRIVATE "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools" src)
target_include_directories(nosp_x164_wide_pose_table SYSTEM PRIVATE
    "${X97_SRC}"
    "${X106_SRC}"
    "${NOSP_ROOT}/external"
    "${NOSP_BUILD}/_deps/raylib-src/src")

target_link_libraries(nosp_x164_wide_pose_table PRIVATE
    "${NOSP_RAYLIB_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x164_wide_pose_table PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x164_wide_pose_table PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
