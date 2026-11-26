# Playground idea 201 (radial basis tree picker): the native pick-timing tool, as a STANDALONE project.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built
# by cpp/build_tool.bat into build-variants/x201. Unlike idea 188's counting tool, it links no engine library: it reads
# the RBF model file and the query file and times the pick. Compiler flags follow idea 188's cpp/CMakeLists.txt.
cmake_minimum_required(VERSION 3.25)
project(nosp_x201_rbf_time LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x201_rbf_time is built with the MSVC toolchain (use cpp/build_tool.bat)")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreadedDLL")

add_executable(nosp_x201_rbf_time src/nosp_x201_rbf_time.cpp)

target_compile_options(nosp_x201_rbf_time PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive-)

set_target_properties(nosp_x201_rbf_time PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
