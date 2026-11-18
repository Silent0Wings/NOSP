# Playground idea 148 (idea 140's tile light lists against a binned baseline): the CPU timing tool, as a STANDALONE project.
# Plan: .ignore/implementation/plan_tiled_lights_binned_baseline.md.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x148. Compiled BY PATH, never copied: idea 106's tile frusta and brute-force cull
# (x106_tiles.cpp), idea 140's native MLP and view inputs (x140_infer.cpp; it also holds idea 140's ONNX Runtime runner, so
# ONNX Runtime is linked and its DLL copied beside the exe, though this tool never opens a session), idea 97's GL string
# helper (x97_gl_timer, GlString only) and src/tools/PowerStatusWin.cpp. Linked in place: raylib (the hidden window, the
# renderer string and the hand-off buffers through rlgl).
#
# No /arch flag: the binned build's AVX2 path is written with intrinsics (mul and add only, no FMA) and chosen at run time
# (cpuid), so its sums are bit for bit the scalar path's and idea 106's.
cmake_minimum_required(VERSION 3.25)
project(nosp_x148_binned_light_lists LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x148_binned_light_lists needs the MSVC toolchain (raylib is linked from build/_deps)")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")

# Hybrid-graphics hints (idea 146's pattern): the exe exports them so Windows gives it the discrete GPU.
option(NOSP_X148_DISCRETE_EXPORTS "Export the hybrid-graphics hints that ask the driver for the discrete GPU" ON)
if(NOSP_X148_DISCRETE_EXPORTS)
    set(NOSP_X148_DISCRETE_EXPORTS_VALUE 1)
else()
    set(NOSP_X148_DISCRETE_EXPORTS_VALUE 0)
endif()

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_BUILD "${NOSP_ROOT}/build")
set(X97_SRC "${NOSP_ROOT}/playground/97_occlusion_pick_cost/cpp/src")
set(X106_SRC "${NOSP_ROOT}/playground/106_tiled_light_lists/cpp/src")
set(X140_SRC "${NOSP_ROOT}/playground/140_tiled_light_lists_counted/cpp/src")

set(NOSP_RAYLIB_LIB "${NOSP_BUILD}/_deps/raylib-build/raylib/raylib.lib")
set(NOSP_ORT_LIB "${NOSP_ROOT}/external/onnxruntime/lib/onnxruntime.lib")
foreach(_lib "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}")
    if(NOT EXISTS "${_lib}")
        message(FATAL_ERROR "missing ${_lib}; build the engine first (cmake --build build --target nosp_structsel)")
    endif()
endforeach()

set(X_SOURCES "${X97_SRC}/x97_gl_timer.cpp" "${X106_SRC}/x106_tiles.cpp" "${X140_SRC}/x140_infer.cpp")
foreach(_src ${X_SOURCES} "${X97_SRC}/x97_gl_timer.hpp" "${X106_SRC}/x106_tiles.hpp" "${X140_SRC}/x140_infer.hpp")
    if(NOT EXISTS "${_src}")
        message(FATAL_ERROR "missing source ${_src}")
    endif()
endforeach()

add_executable(nosp_x148_binned_light_lists
    src/nosp_x148_binned_light_lists.cpp
    src/x148_binned.cpp
    ${X_SOURCES}
    "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")

target_compile_definitions(nosp_x148_binned_light_lists PRIVATE
    GRAPHICS_API_OPENGL_33
    PLATFORM_DESKTOP
    NOSP_X148_DISCRETE_EXPORTS=${NOSP_X148_DISCRETE_EXPORTS_VALUE}
    _CRT_SECURE_NO_WARNINGS)

target_compile_options(nosp_x148_binned_light_lists PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /external:W0 /fp:precise)

target_include_directories(nosp_x148_binned_light_lists PRIVATE "${NOSP_ROOT}/include" "${NOSP_ROOT}/src/tools" src)
target_include_directories(nosp_x148_binned_light_lists SYSTEM PRIVATE
    "${X97_SRC}"
    "${X106_SRC}"
    "${X140_SRC}"
    "${NOSP_ROOT}/external"
    "${NOSP_BUILD}/_deps/raylib-src/src"
    "${NOSP_ROOT}/external/onnxruntime/include")

target_link_libraries(nosp_x148_binned_light_lists PRIVATE
    "${NOSP_RAYLIB_LIB}" "${NOSP_ORT_LIB}"
    opengl32.lib glu32.lib winmm.lib
    kernel32.lib user32.lib gdi32.lib winspool.lib shell32.lib ole32.lib oleaut32.lib uuid.lib comdlg32.lib advapi32.lib)
target_link_options(nosp_x148_binned_light_lists PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x148_binned_light_lists PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# The exe imports onnxruntime.dll (through idea 140's x140_infer.cpp); keep a copy beside it so it starts.
foreach(_dll onnxruntime.dll onnxruntime_providers_shared.dll)
    if(EXISTS "${NOSP_ROOT}/external/onnxruntime/lib/${_dll}")
        add_custom_command(TARGET nosp_x148_binned_light_lists POST_BUILD
            COMMAND ${CMAKE_COMMAND} -E copy_if_different
                    "${NOSP_ROOT}/external/onnxruntime/lib/${_dll}" "$<TARGET_FILE_DIR:nosp_x148_binned_light_lists>")
    endif()
endforeach()
