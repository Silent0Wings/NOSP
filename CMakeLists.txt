cmake_minimum_required(VERSION 3.20)
project(NOSP LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# Options
option(NOSP_BUILD_BENCHMARKS "Build Google Benchmark test runner" ON)
option(NOSP_ENABLE_TRACY "Enable Tracy profiler instrumentation" OFF)
option(NOSP_BUILD_TESTS "Build unit tests" ON)

# Include directories
include_directories(
    ${CMAKE_CURRENT_SOURCE_DIR}/include
    ${CMAKE_CURRENT_SOURCE_DIR}/external
)

# -----------------------------------------------------------------------------
# Raylib Dependency
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/external/raylib/CMakeLists.txt")
    message(STATUS "NOSP: Using local Raylib source in external/raylib")
    set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
    set(BUILD_GAMES OFF CACHE BOOL "" FORCE)
    add_subdirectory(external/raylib EXCLUDE_FROM_ALL)
else()
    message(STATUS "NOSP: Fetching Raylib via FetchContent")
    include(FetchContent)
    FetchContent_Declare(
        raylib
        GIT_REPOSITORY https://github.com/raysan5/raylib.git
        GIT_TAG master
    )
    set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
    set(BUILD_GAMES OFF CACHE BOOL "" FORCE)
    FetchContent_MakeAvailable(raylib)
endif()

# -----------------------------------------------------------------------------
# ONNX Runtime Dependency (C++ API)
# -----------------------------------------------------------------------------
if(NOT DEFINED ONNXRUNTIME_ROOT)
    set(ONNXRUNTIME_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/external/onnxruntime")
endif()

if(EXISTS "${ONNXRUNTIME_ROOT}/include/onnxruntime_cxx_api.h")
    message(STATUS "NOSP: Found ONNX Runtime at ${ONNXRUNTIME_ROOT}")
    add_library(onnxruntime SHARED IMPORTED)
    
    if(WIN32)
        if(EXISTS "${ONNXRUNTIME_ROOT}/lib/onnxruntime.lib")
            set(ONNX_IMPLIB "${ONNXRUNTIME_ROOT}/lib/onnxruntime.lib")
        else()
            set(ONNX_IMPLIB "${ONNXRUNTIME_ROOT}/bin/onnxruntime.lib")
        endif()
        
        if(EXISTS "${ONNXRUNTIME_ROOT}/bin/onnxruntime.dll")
            set(ONNX_DLL "${ONNXRUNTIME_ROOT}/bin/onnxruntime.dll")
        else()
            set(ONNX_DLL "${ONNXRUNTIME_ROOT}/lib/onnxruntime.dll")
        endif()

        set_target_properties(onnxruntime PROPERTIES
            IMPORTED_IMPLIB "${ONNX_IMPLIB}"
            IMPORTED_LOCATION "${ONNX_DLL}"
            INTERFACE_INCLUDE_DIRECTORIES "${ONNXRUNTIME_ROOT}/include"
        )
    else()
        set_target_properties(onnxruntime PROPERTIES
            IMPORTED_LOCATION "${ONNXRUNTIME_ROOT}/lib/libonnxruntime.so"
            INTERFACE_INCLUDE_DIRECTORIES "${ONNXRUNTIME_ROOT}/include"
        )
    endif()
    set(NOSP_HAVE_ONNXRUNTIME TRUE)
else()
    message(STATUS "NOSP: ONNX Runtime not detected in external/onnxruntime. Neural inference mock fallback enabled.")
    set(NOSP_HAVE_ONNXRUNTIME FALSE)
endif()

# -----------------------------------------------------------------------------
# Source Files Discovery
# -----------------------------------------------------------------------------
file(GLOB_RECURSE NOSP_CORE_SOURCES
    "${CMAKE_CURRENT_SOURCE_DIR}/src/camera/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/neural/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/render/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/benchmark/*.cpp"
)

# Exclude standalone demo entry points from core engine sources
# (they define their own main() and live in their own targets)
list(FILTER NOSP_CORE_SOURCES EXCLUDE REGEX ".*Demo\\.cpp$")

# -----------------------------------------------------------------------------
# Main Interactive Raylib Application Target
# -----------------------------------------------------------------------------
add_executable(nosp_app
    src/main.cpp
    ${NOSP_CORE_SOURCES}
)

target_include_directories(nosp_app PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/include
    ${CMAKE_CURRENT_SOURCE_DIR}/external
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Indexicon-Spatial-Library-main/indexes
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/single_include
)

target_link_libraries(nosp_app PRIVATE raylib)

if(NOSP_HAVE_ONNXRUNTIME)
    target_link_libraries(nosp_app PRIVATE onnxruntime)
    target_compile_definitions(nosp_app PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
    
    # Copy DLL to output directory on Windows
    if(WIN32 AND EXISTS "${ONNX_DLL}")
        add_custom_command(TARGET nosp_app POST_BUILD
            COMMAND ${CMAKE_COMMAND} -E copy_if_different
            "${ONNX_DLL}"
            "$<TARGET_FILE_DIR:nosp_app>"
        )
    endif()
endif()

if(WIN32)
    target_link_libraries(nosp_app PRIVATE winmm)
endif()

# -----------------------------------------------------------------------------
# Google Benchmark Microbenchmark Target (Optional)
# -----------------------------------------------------------------------------
if(NOSP_BUILD_BENCHMARKS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/benchmark/BenchmarkMain.cpp")
    include(FetchContent)
    FetchContent_Declare(
        benchmark
        GIT_REPOSITORY https://github.com/google/benchmark.git
        GIT_TAG v1.8.3
    )
    set(BENCHMARK_ENABLE_TESTING OFF CACHE BOOL "" FORCE)
    FetchContent_MakeAvailable(benchmark)

    add_executable(nosp_benchmark
        src/benchmark/BenchmarkMain.cpp
        ${NOSP_CORE_SOURCES}
    )
    target_include_directories(nosp_benchmark PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_benchmark PRIVATE benchmark::benchmark raylib)
    if(NOSP_HAVE_ONNXRUNTIME)
        target_link_libraries(nosp_benchmark PRIVATE onnxruntime)
        target_compile_definitions(nosp_benchmark PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
    endif()
endif()

# -----------------------------------------------------------------------------
# Unit Tests
# -----------------------------------------------------------------------------
if(NOSP_BUILD_TESTS)
    enable_testing()

    add_executable(nosp_tests
        tests/camera/test_orbit_rig.cpp
        src/camera/OrbitRig.cpp
    )
    target_include_directories(nosp_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    # Math core references Raylib data types only, but link raylib for safety.
    target_link_libraries(nosp_tests PRIVATE raylib)

    add_test(NAME orbit_rig COMMAND nosp_tests)

    # Separate executable: each test file owns its own main().
    add_executable(nosp_serializer_tests
        tests/camera/test_pose_serializer.cpp
        src/camera/OrbitRig.cpp
        src/camera/PoseSerializer.cpp
    )
    target_include_directories(nosp_serializer_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_serializer_tests PRIVATE raylib)

    add_test(NAME pose_serializer COMMAND nosp_serializer_tests)

    # Separate executable: each test file owns its own main().
    add_executable(nosp_traversal_tests
        tests/spatial/test_traversal_kernel.cpp
        src/spatial/TraversalKernel.cpp
    )
    target_include_directories(nosp_traversal_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_traversal_tests PRIVATE raylib)

    add_test(NAME traversal_kernel COMMAND nosp_traversal_tests)

    # Separate executable: each test file owns its own main().
    add_executable(nosp_slicer_tests
        tests/spatial/test_mesh_splitter.cpp
        src/spatial/MeshSplitter.cpp
    )
    target_include_directories(nosp_slicer_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_slicer_tests PRIVATE raylib)

    add_test(NAME mesh_splitter COMMAND nosp_slicer_tests)

    # Separate executable: each test file owns its own main().
    add_executable(nosp_builder_tests
        tests/spatial/test_split_constrained_builder.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
    )
    target_include_directories(nosp_builder_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_builder_tests PRIVATE raylib)

    add_test(NAME split_constrained_builder COMMAND nosp_builder_tests)

    # Separate executable: viewpoint metric profiler test suite.
    add_executable(nosp_profiler_tests
        tests/camera/test_viewpoint_metric_profiler.cpp
        src/camera/ViewpointMetricProfiler.cpp
        src/spatial/TraversalKernel.cpp
    )
    target_include_directories(nosp_profiler_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_profiler_tests PRIVATE raylib)

    add_test(NAME viewpoint_metric_profiler COMMAND nosp_profiler_tests)

    # Optimal Slice Evaluator test suite
    add_executable(nosp_evaluator_tests
        tests/spatial/test_optimal_slice_evaluator.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/camera/ViewpointMetricProfiler.cpp
    )
    target_include_directories(nosp_evaluator_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_evaluator_tests PRIVATE raylib)
    add_test(NAME optimal_slice_evaluator COMMAND nosp_evaluator_tests)

    # Partition Config Schema test suite
    add_executable(nosp_partition_config_tests
        tests/spatial/test_partition_config_schema.cpp
        src/spatial/PartitionConfigSchema.cpp
    )
    target_include_directories(nosp_partition_config_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_partition_config_tests PRIVATE raylib)
    add_test(NAME partition_config_schema COMMAND nosp_partition_config_tests)

    # Dataset Schema Contract test suite
    add_executable(nosp_dataset_schema_tests
        tests/spatial/test_dataset_schema.cpp
    )
    target_include_directories(nosp_dataset_schema_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_dataset_schema_tests PRIVATE raylib)
    add_test(NAME dataset_schema_contract COMMAND nosp_dataset_schema_tests)
endif()

# -----------------------------------------------------------------------------
# Orbit Rig Debug Demo (own main(); excluded from NOSP_CORE_SOURCES above)
# -----------------------------------------------------------------------------
add_executable(nosp_orbit_demo
    src/camera/OrbitRigDemo.cpp
    src/camera/OrbitRig.cpp
)
target_include_directories(nosp_orbit_demo PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/include
    ${CMAKE_CURRENT_SOURCE_DIR}/external
)
target_link_libraries(nosp_orbit_demo PRIVATE raylib)
if(WIN32)
    target_link_libraries(nosp_orbit_demo PRIVATE winmm)
endif()
