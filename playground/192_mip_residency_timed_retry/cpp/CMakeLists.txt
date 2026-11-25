# Playground idea 192 (timed retry of loser 113): the timed residency tool, as a STANDALONE project. Per view and arm it times
# the decision (native CPU: feature build, MLP forward from flat float32 weights, greedy plan step, feedback score), the
# stall uploads and the prefetch uploads. Copied from idea 113's tool (playground/113_mip_residency_prefetch/cpp), never edited there.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x192, and links the engine's already-built raylib in place. Engine code is not
# copied. src/tools/PowerStatusWin.cpp is compiled in place by path for the AC-power check, as idea 113 does.
cmake_minimum_required(VERSION 3.25)
project(nosp_x192_mip_residency_timed LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x192_mip_residency_timed links MSVC-built libraries (raylib); use the MSVC toolchain")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")  # -MD, as the engine's libraries

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")

set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
if(NOT EXISTS "${NOSP_RAYLIB_LIB}")
    message(FATAL_ERROR "missing ${NOSP_RAYLIB_LIB}; build the engine first (cmake --build build --target nosp_structsel)")
endif()

add_executable(nosp_x192_mip_residency_timed
    src/nosp_x192_mip_residency_timed.cpp
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

target_compile_definitions(nosp_x192_mip_residency_timed PRIVATE
    GRAPHICS_API_OPENGL_33
    PLATFORM_DESKTOP
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x192_mip_residency_timed PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0)

target_include_directories(nosp_x192_mip_residency_timed PRIVATE "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools")
target_include_directories(nosp_x192_mip_residency_timed SYSTEM PRIVATE
    "${NOSP_BUILD}/_deps/raylib-src/src")

target_link_libraries(nosp_x192_mip_residency_timed PRIVATE
    "${NOSP_RAYLIB_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x192_mip_residency_timed PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x192_mip_residency_timed PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
