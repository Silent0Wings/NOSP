# =============================================================================
# Pipeline-stage examples E10, E11 and E12 (plan_pipeline_stage_examples.md)
# =============================================================================
# The last three pipeline stages, on top of the frozen step-player framework:
#
#   E10  nosp_ex_inference_rebuild   Neural Runtime    ORDER 1000
#   E11  nosp_ex_instance_culling    Spatial Indexing  ORDER 1100
#   E12  nosp_ex_compare_backends    Benchmark         ORDER 1200
#
# Each example is a window-free model (`src/render/example/models/*.cpp`) plus a
# thin Raylib view (`src/examples/<category>/*.cpp`). The model is compiled into
# BOTH the example target and its unit-test target, so the on-screen claim and
# the headless test exercise the same translation unit.
#
# Each of the three covers a stage whose full feature has NOT landed. The
# examples report the blocking backlog entry ("unavailable: <entry>") in their
# narration and draw no substitute; the parts that do exist run, step, narrate
# and verify for real. See the file-header comments in each model for the exact
# split.
#
# This fragment is included by the glob at the end of CMakeLists.txt, so nothing
# in CMakeLists.txt has to change. It is a no-op unless the framework library and
# its own sources are present, so a checkout that has not landed them (or this
# fragment's sources) still configures cleanly.
# =============================================================================

set(_nosp_ex_e10_view "${CMAKE_CURRENT_SOURCE_DIR}/src/examples/neural_runtime/InferenceRebuildExample.cpp")
set(_nosp_ex_e11_view "${CMAKE_CURRENT_SOURCE_DIR}/src/examples/spatial_indexing/InstanceCullingExample.cpp")
set(_nosp_ex_e12_view "${CMAKE_CURRENT_SOURCE_DIR}/src/examples/benchmark/CompareBackendsExample.cpp")
set(_nosp_ex_e10_model "${CMAKE_CURRENT_SOURCE_DIR}/src/render/example/models/InferenceRebuildModel.cpp")
set(_nosp_ex_e11_model "${CMAKE_CURRENT_SOURCE_DIR}/src/render/example/models/InstanceCullingModel.cpp")
set(_nosp_ex_e12_model "${CMAKE_CURRENT_SOURCE_DIR}/src/render/example/models/CompareBackendsModel.cpp")
set(_nosp_ex_e10_test "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/examples/test_inference_rebuild_model.cpp")
set(_nosp_ex_e11_test "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/examples/test_instance_culling_model.cpp")
set(_nosp_ex_e12_test "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/examples/test_compare_backends_model.cpp")

# The real modules each example drives. Kept in one place because the example and
# its unit test must link exactly the same set, or "the test proves what the
# example shows" would stop being true.
set(_nosp_ex_e10_modules
    src/neural/DynamicPartitionController.cpp
    src/neural/SplitStabilizer.cpp
    src/neural/PoseTensorEncoder.cpp
    src/neural/PredictionCache.cpp
    src/spatial/SplitConstrainedBuilder.cpp
    src/spatial/MeshSplitter.cpp
    src/spatial/TraversalKernel.cpp
    src/spatial/ViewAlignedSplitter.cpp
    src/camera/OrbitRig.cpp
    src/camera/ViewpointMetricProfiler.cpp
    # The bound Model 1 path (2026-10-17): ConfigureModel1 + the ONNX bridge.
    src/neural/RuntimeReplay.cpp
    src/neural/OnnxRuntimeBridge.cpp
    src/spatial/OptimalSliceEvaluator.cpp
    src/spatial/SplitFamily.cpp
)
set(_nosp_ex_e11_modules
    src/spatial/NOSPNeuralIndex.cpp
    src/spatial/BruteForceIndex.cpp
    src/spatial/MeshSplitter.cpp
    src/spatial/ViewAlignedSplitter.cpp
    src/camera/OrbitRig.cpp
)
set(_nosp_ex_e12_modules
    src/spatial/BruteForceIndex.cpp
    src/spatial/UniformGridIndex.cpp
    src/spatial/OctreeIndex.cpp
    src/spatial/BVHIndex.cpp
    # nosp-neural-index harness registration (2026-10-28): the fifth backend.
    src/spatial/NOSPNeuralIndex.cpp
    src/spatial/ViewAlignedSplitter.cpp
    src/spatial/MeshSplitter.cpp
    src/camera/OrbitRig.cpp
)

if(NOT TARGET nosp_example_framework)
    message(STATUS
        "NOSP: cmake/examples/23_e10_e12.cmake skipped -- nosp_example_framework "
        "is not built (E10/E11/E12 need its CLI, panels and mesh loader)")
    return()
endif()

# -----------------------------------------------------------------------------
# Strict warnings for the new examples and their tests.
# -----------------------------------------------------------------------------
# These targets are new code with no legacy warning budget. Declared locally
# rather than reusing the framework fragment's helper, so this fragment keeps
# working whatever the include order is.
function(_nosp_ex_e10_e12_tighten target)
    if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(${target} PRIVATE -Wall -Wextra)
    endif()
    if(MINGW)
        # `%zu` is how this repository prints size_t; selecting MinGW's ANSI stdio
        # makes the format checker and the runtime agree on C99 semantics.
        target_compile_definitions(${target} PRIVATE __USE_MINGW_ANSI_STDIO=1)
    endif()
    if(EXISTS "${CMAKE_SOURCE_DIR}/external/raylib/src")
        target_include_directories(${target} SYSTEM PRIVATE
            "${CMAKE_SOURCE_DIR}/external/raylib/src")
    endif()
endfunction()

# -----------------------------------------------------------------------------
# E10 -- nosp_ex_inference_rebuild
# -----------------------------------------------------------------------------
if(EXISTS "${_nosp_ex_e10_view}" AND EXISTS "${_nosp_ex_e10_model}")
    nosp_add_example(nosp_ex_inference_rebuild
        CATEGORY "Neural Runtime"
        EXAMPLE_ID "E10"
        ORDER 1000
        TITLE "Inference & Rebuild Runtime Loop"
        SUMMARY "Per-frame runtime loop over a scripted camera path: the real DynamicPartitionController refit gate, the real PredictionCache bookkeeping, the real SAH rebuild and its real traversal cost on real rays. The bound Model 1 ONNX has not landed, so the ONNX outputs, the stabilizer decision and the neural forced-root tree are reported as 'unavailable: runtime-inference-replay-runner' and never fabricated."
        KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
        SOURCES
            src/examples/neural_runtime/InferenceRebuildExample.cpp
            src/render/example/models/InferenceRebuildModel.cpp
            ${_nosp_ex_e10_modules}
        LIBS nosp_example_framework raylib
        VERIFY
    )
    _nosp_ex_e10_e12_tighten(nosp_ex_inference_rebuild)
    # The bound Model 1 runs through ONNX Runtime, like nosp_runtime_replay.
    if(NOSP_HAVE_ONNXRUNTIME)
        target_link_libraries(nosp_ex_inference_rebuild PRIVATE onnxruntime)
        target_compile_definitions(nosp_ex_inference_rebuild PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
    endif()
endif()

# -----------------------------------------------------------------------------
# E11 -- nosp_ex_instance_culling
# -----------------------------------------------------------------------------
if(EXISTS "${_nosp_ex_e11_view}" AND EXISTS "${_nosp_ex_e11_model}")
    nosp_add_example(nosp_ex_instance_culling
        CATEGORY "Spatial Indexing"
        EXAMPLE_ID "E11"
        ORDER 1100
        TITLE "Culling Stand-in: per-triangle AABBs (instances unavailable)"
        SUMMARY "STAND-IN: placed bunny instances are unavailable (test-scene-generator), so this culls ONE AABB PER BUNNY TRIANGLE instead. Frustum culling of that mesh-derived set driven through NOSPNeuralIndex's two real sub-volume partitions -- dominant axis and view-aligned depth -- with the per-sub-volume AABB test and the counts. The visible set is compared with the real BruteForceIndex oracle for every view, and 0 mismatches is enforced. Deterministic multi-instance scenes and a real predictor have not landed, so they are reported as 'unavailable: test-scene-generator' and 'unavailable: neural-index-real-predictor'."
        KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
        SOURCES
            src/examples/spatial_indexing/InstanceCullingExample.cpp
            src/render/example/models/InstanceCullingModel.cpp
            ${_nosp_ex_e11_modules}
        LIBS nosp_example_framework raylib
        VERIFY
    )
    _nosp_ex_e10_e12_tighten(nosp_ex_instance_culling)
endif()

# -----------------------------------------------------------------------------
# E12 -- nosp_ex_compare_backends
# -----------------------------------------------------------------------------
# `UniformGridIndex` / `BVHIndex` consume third-party headers, so their include
# dirs are wired exactly as the existing benchmark GUI demo wires them, with the
# Stage 1 SYSTEM audit of plan_strict_warning_flags_enforcement applied:
# external/Octree/include, sparse_spatial_hash and bvh are all third-party and
# SYSTEM (their warnings have no budget here).
if(EXISTS "${_nosp_ex_e12_view}" AND EXISTS "${_nosp_ex_e12_model}")
    nosp_add_example(nosp_ex_compare_backends
        CATEGORY "Benchmark"
        EXAMPLE_ID "E12"
        ORDER 1200
        TITLE "Backend Comparison (identical views, oracle parity)"
        SUMMARY "STAND-IN object set: one AABB per bunny triangle (placed instances unavailable: test-scene-generator). The same shared view set pushed through BruteForceIndex, UniformGridIndex, OctreeIndex, BVHIndex and NOSPNeuralIndex (view-dependent: repartitioned per view by SetView, outside the timed query), with per-backend visible counts, memory, live query latency and oracle-parity results. One Frustum per view is fed unchanged to every backend, and every backend must return exactly the BruteForceIndex visible set. The comparison-harness scenario catalogue has not landed, so it is reported as 'unavailable: comparison-harness'."
        KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
        SYSTEM_INCLUDE_DIRS
            ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src
        SOURCES
            src/examples/benchmark/CompareBackendsExample.cpp
            src/render/example/models/CompareBackendsModel.cpp
            ${_nosp_ex_e12_modules}
        LIBS nosp_example_framework raylib
        VERIFY
    )
    _nosp_ex_e10_e12_tighten(nosp_ex_compare_backends)
endif()

# -----------------------------------------------------------------------------
# Unit tests: the model's step sequence and invariants without a window
# -----------------------------------------------------------------------------
# One executable per model, each owning its own main(). They link the SAME model
# TU and the SAME real modules as the example, so a green test is evidence about
# the example and not about a parallel implementation.
if(NOSP_BUILD_TESTS)
    enable_testing()

    function(_nosp_ex_e10_e12_add_test target ctest_name source)
        if(NOT EXISTS "${source}")
            return()
        endif()
        if(TARGET ${target})
            message(FATAL_ERROR "NOSP 23_e10_e12.cmake: target ${target} already exists")
        endif()
        add_executable(${target} "${source}" ${ARGN})
        target_link_libraries(${target} PRIVATE nosp_example_framework)
        _nosp_ex_e10_e12_tighten(${target})
        set_target_properties(${target} PROPERTIES
            RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests"
            RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/tests"
            RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/tests"
            RUNTIME_OUTPUT_DIRECTORY_RELWITHDEBINFO "${CMAKE_BINARY_DIR}/tests"
            RUNTIME_OUTPUT_DIRECTORY_MINSIZEREL "${CMAKE_BINARY_DIR}/tests"
        )
        # Run from the source root so the canonical bunny resolves.
        add_test(NAME ${ctest_name} COMMAND ${target}
                 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
        set_tests_properties(${ctest_name} PROPERTIES
            TIMEOUT 600
            LABELS "examples;models"
        )
    endfunction()

    _nosp_ex_e10_e12_add_test(nosp_inference_rebuild_model_tests inference_rebuild_model
        "${_nosp_ex_e10_test}"
        src/render/example/models/InferenceRebuildModel.cpp
        ${_nosp_ex_e10_modules})
    if(TARGET nosp_inference_rebuild_model_tests AND NOSP_HAVE_ONNXRUNTIME)
        target_link_libraries(nosp_inference_rebuild_model_tests PRIVATE onnxruntime)
        target_compile_definitions(nosp_inference_rebuild_model_tests PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
        # The bound-model block runs against the documented runtime model
        # (runtime_replay_bunny.md). It is a build artifact, so its absence is
        # stated at configure time, not hidden behind a green test.
        set(_nosp_e10_model "${CMAKE_SOURCE_DIR}/build/runtime_replay/model1_bunny.onnx")
        if(EXISTS "${_nosp_e10_model}")
            set_tests_properties(inference_rebuild_model PROPERTIES
                ENVIRONMENT "NOSP_E10_MODEL=${_nosp_e10_model}")
        else()
            message(STATUS "NOSP E10: ${_nosp_e10_model} not found -- the bound-model block of "
                           "inference_rebuild_model will report itself NOT RUN")
        endif()
    endif()

    _nosp_ex_e10_e12_add_test(nosp_instance_culling_model_tests instance_culling_model
        "${_nosp_ex_e11_test}"
        src/render/example/models/InstanceCullingModel.cpp
        ${_nosp_ex_e11_modules})

    _nosp_ex_e10_e12_add_test(nosp_compare_backends_model_tests compare_backends_model
        "${_nosp_ex_e12_test}"
        src/render/example/models/CompareBackendsModel.cpp
        ${_nosp_ex_e12_modules})
    if(TARGET nosp_compare_backends_model_tests)
        # Stage 1 SYSTEM audit: Octree is third-party, so it joins the SYSTEM
        # block (was a non-SYSTEM include dir).
        target_include_directories(nosp_compare_backends_model_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src)
    endif()
endif()
