# Playground idea 151 (idea 120's fixed variant: the frustum decision and its network on the GPU): the timing tool, as a
# STANDALONE project. Plan: .ignore/implementation/plan_frustum_early_stop_gpu_network.md.
#
# It is never add_subdirectory'd from the root CMakeLists.txt and never writes to build/bin. It is configured and built by
# cpp/build_tool.bat into build-variants/x151. It links no engine library and no raylib: Win32, WGL and OpenGL 4.3 only
# (compute shaders, shader storage buffers, an indirect multi-draw). The shaders are string literals in src/x151_shaders.hpp.
cmake_minimum_required(VERSION 3.25)
project(nosp_x151_frustum_gpu_net LANGUAGES CXX)

if(NOT MSVC)
    message(FATAL_ERROR "nosp_x151_frustum_gpu_net is built with the MSVC toolchain (cl), as the other playground tools")
endif()
if(NOT CMAKE_BUILD_TYPE AND NOT CMAKE_CONFIGURATION_TYPES)
    set(CMAKE_BUILD_TYPE Release)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

add_executable(nosp_x151_frustum_gpu_net src/nosp_x151_frustum_gpu_net.cpp)

target_include_directories(nosp_x151_frustum_gpu_net PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_compile_definitions(nosp_x151_frustum_gpu_net PRIVATE _CRT_SECURE_NO_WARNINGS)
target_compile_options(nosp_x151_frustum_gpu_net PRIVATE /EHsc /O2 /Ob2 /DNDEBUG /W4 /permissive-)
target_link_libraries(nosp_x151_frustum_gpu_net PRIVATE opengl32.lib gdi32.lib user32.lib kernel32.lib)
target_link_options(nosp_x151_frustum_gpu_net PRIVATE /INCREMENTAL:NO /SUBSYSTEM:CONSOLE)

set_target_properties(nosp_x151_frustum_gpu_net PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
