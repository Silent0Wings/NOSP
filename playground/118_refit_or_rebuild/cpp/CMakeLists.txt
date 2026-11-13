# Playground idea 118 (a learned refit-or-rebuild decision per tree node in moving scenes): the tree-update timing tool, as a
# STANDALONE project. It needs no engine library and no GL: the tree, the refit, the subtree rebuild and the learned roots are
# in x118_tree.cpp, and the AC-power check is src/tools/PowerStatusWin.cpp, compiled in place by path, as idea 97 does.
# Plan: .ignore/implementation/plan_refit_or_rebuild.md, sections 3.4 and 3.6.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x118.
cmake_minimum_required(VERSION 3.25)
project(nosp_x118_refit_or_rebuild LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x118_refit_or_rebuild uses the MSVC toolchain (as the other timing tools)")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

get_filename_component(NOSP_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/../../.." ABSOLUTE)
set(NOSP_POWER_SRC "${NOSP_ROOT}/src/tools/PowerStatusWin.cpp")
if(NOT EXISTS "${NOSP_POWER_SRC}")
    message(FATAL_ERROR "missing ${NOSP_POWER_SRC}")
endif()

add_executable(nosp_x118_refit_or_rebuild
    src/nosp_x118_refit_or_rebuild.cpp
    src/x118_tree.cpp
    "${NOSP_POWER_SRC}")

target_compile_definitions(nosp_x118_refit_or_rebuild PRIVATE _CRT_SECURE_NO_WARNINGS)
target_compile_options(nosp_x118_refit_or_rebuild PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive-)
target_include_directories(nosp_x118_refit_or_rebuild PRIVATE "${NOSP_ROOT}/src/tools")

# TODO(main session): confirm src/tools/PowerStatusWin.cpp links with kernel32 alone (no other engine symbols) on the first build.
target_link_libraries(nosp_x118_refit_or_rebuild PRIVATE kernel32.lib)
target_link_options(nosp_x118_refit_or_rebuild PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x118_refit_or_rebuild PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
