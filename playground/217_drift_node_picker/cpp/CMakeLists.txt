# Playground idea 217 (a learned per-node rebuild picker for drifting motion): the timing tool, as a STANDALONE project, like
# idea 184's. Plan: .ignore/implementation/plan_217_drift_node_picker.md, sections 6 and 13.
#
# Built by cpp/build_tool.bat into build-variants/x217. Never add_subdirectory'd from the root CMakeLists.txt and never
# writes to build/bin. It needs no engine library and no GL: the tree is idea 184's x184_tree.cpp, compiled by path (read
# only, not copied, not edited), the scorers are src/x217_picker.cpp, and the AC-power check is
# src/tools/PowerStatusWin.cpp, compiled by path, as idea 184 does.
#
# Flags: the same as idea 184's tool for every file (so the tree code is built as the pinned x184 tool builds it; the flow
# checks the two tools against each other). Only src/x217_picker.cpp adds /arch:AVX2: the network's timed path uses AVX2 and
# FMA intrinsics, so the tool needs a CPU with AVX2.
cmake_minimum_required(VERSION 3.25)
project(nosp_x217_drift_picker LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x217_drift_picker uses the MSVC toolchain (as the other timing tools)")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_POWER_SRC "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")
set(X184_SRC_DIR "${NOSP_ROOT}/playground/184_refit_or_rebuild_reset/cpp/src")
set(X184_TREE_SRC "${X184_SRC_DIR}/x184_tree.cpp")
foreach(f "${NOSP_POWER_SRC}" "${X184_TREE_SRC}" "${X184_SRC_DIR}/x184_tree.hpp")
    if(NOT EXISTS "${f}")
        message(FATAL_ERROR "missing ${f}")
    endif()
endforeach()

add_executable(nosp_x217_drift_picker
    src/nosp_x217_drift_picker.cpp
    src/x217_picker.cpp
    "${X184_TREE_SRC}"
    "${NOSP_POWER_SRC}")

target_compile_definitions(nosp_x217_drift_picker PRIVATE _CRT_SECURE_NO_WARNINGS)
target_compile_options(nosp_x217_drift_picker PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive-)
set_source_files_properties(src/x217_picker.cpp PROPERTIES COMPILE_OPTIONS "/arch:AVX2")
target_include_directories(nosp_x217_drift_picker PRIVATE "${NOSP_ROOT}/src/tools" "${X184_SRC_DIR}")

# PowerStatusWin.cpp needs only kernel32 (GetSystemPowerStatus); no other engine symbol is linked.
target_link_libraries(nosp_x217_drift_picker PRIVATE kernel32.lib)
target_link_options(nosp_x217_drift_picker PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x217_drift_picker PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
