# Playground idea 207 (tree-model picker): the native pick-timing tool, as a STANDALONE project.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built
# by cpp/build_tool.bat into build-variants/x207. It links no engine library: it reads the flat tree model file and the
# stored-view table, and times the pick. Compiler flags follow idea 201's cpp/CMakeLists.txt.
cmake_minimum_required(VERSION 3.25)
project(nosp_x207_tree_time LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x207_tree_time is built with the MSVC toolchain (use cpp/build_tool.bat)")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")

add_executable(nosp_x207_tree_time src/nosp_x207_tree_time.cpp)

target_compile_options(nosp_x207_tree_time PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive-)

set_target_properties(nosp_x207_tree_time PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
