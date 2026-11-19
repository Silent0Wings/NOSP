# Playground idea 157 (grid classifier with offset bins): the native per-view decision tool, as a STANDALONE project.
# Plan: .ignore/implementation/plan_grid_classifier_offset_bins.md.
# It times one decision per view on the CPU: feature building, then a hand-written float32 MLP (AVX2 + FMA, or the
# portable scalar fallback). No ONNX Runtime, no engine code, no GPU: the tool links nothing but the C++ runtime.
#
# Never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. Configured and built by
# cpp/build_tool.bat into build-variants/x157.
cmake_minimum_required(VERSION 3.25)
project(nosp_x157_infer LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x157_infer is built with the MSVC toolchain (cpp/build_tool.bat)")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_executable(nosp_x157_infer src/nosp_x157_infer.cpp src/x157_avx2.cpp)

target_compile_options(nosp_x157_infer PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive- /fp:precise)
# Only the AVX2 kernels are compiled with /arch:AVX2. The rest stays on the default instruction set, so the tool
# starts on a CPU without AVX2 and takes the scalar fallback there.
set_source_files_properties(src/x157_avx2.cpp PROPERTIES COMPILE_OPTIONS "/arch:AVX2")

target_link_libraries(nosp_x157_infer PRIVATE kernel32.lib)
target_link_options(nosp_x157_infer PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x157_infer PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
