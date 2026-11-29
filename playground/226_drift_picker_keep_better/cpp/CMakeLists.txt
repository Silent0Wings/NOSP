# Playground idea 226 (the drift picker that keeps the better subtree): the timing tool, as a STANDALONE project, like idea 217's.
# Plan: .ignore/implementation/plan_226_drift_picker_keep_better.md.
#
# Built by cpp/build_tool.bat into build-variants/x226. Never add_subdirectory'd from the root CMakeLists.txt and never
# writes to build/bin. It needs no engine library and no GL. src/nosp_x226_drift_picker.cpp is a copy of idea 224's tool (idea 217's with a net) with
# the keep-better rule added; idea 217's picker (x217_picker.cpp and x217_picker.hpp), idea 184's tree (x184_tree.cpp) and the
# AC-power check (src/tools/PowerStatusWin.cpp) are compiled BY PATH from their own folders (read only, not copied, not
# edited), exactly as idea 217's own CMakeLists.txt does.
#
# Flags: the same as idea 217's. Only x217_picker.cpp adds /arch:AVX2 (the network's timed path uses AVX2 and FMA
# intrinsics, so the tool needs a CPU with AVX2).
cmake_minimum_required(VERSION 3.25)
project(nosp_x226_drift_picker LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x226_drift_picker uses the MSVC toolchain (as the other timing tools)")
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
set(X217_SRC_DIR "${NOSP_ROOT}/playground/217_drift_node_picker/cpp/src")
set(X217_PICKER_SRC "${X217_SRC_DIR}/x217_picker.cpp")
foreach(f "${NOSP_POWER_SRC}" "${X184_TREE_SRC}" "${X184_SRC_DIR}/x184_tree.hpp" "${X217_PICKER_SRC}" "${X217_SRC_DIR}/x217_picker.hpp")
    if(NOT EXISTS "${f}")
        message(FATAL_ERROR "missing ${f}")
    endif()
endforeach()

add_executable(nosp_x226_drift_picker
    src/nosp_x226_drift_picker.cpp
    "${X217_PICKER_SRC}"
    "${X184_TREE_SRC}"
    "${NOSP_POWER_SRC}")

target_compile_definitions(nosp_x226_drift_picker PRIVATE _CRT_SECURE_NO_WARNINGS)
target_compile_options(nosp_x226_drift_picker PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive-)
set_source_files_properties("${X217_PICKER_SRC}" PROPERTIES COMPILE_OPTIONS "/arch:AVX2")
target_include_directories(nosp_x226_drift_picker PRIVATE "${NOSP_ROOT}/src/tools" "${X184_SRC_DIR}" "${X217_SRC_DIR}")

# PowerStatusWin.cpp needs only kernel32 (GetSystemPowerStatus); no other engine symbol is linked.
target_link_libraries(nosp_x226_drift_picker PRIVATE kernel32.lib)
target_link_options(nosp_x226_drift_picker PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x226_drift_picker PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
