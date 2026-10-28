# =============================================================================
# Pipeline-stage examples E01-E03 (plan_pipeline_stage_examples.md, stage 2 item 1)
# =============================================================================
# One delay-stepped, self-verifying architectural snapshot per pipeline piece:
#
#   E01 nosp_ex_mesh_asset       Data Collection  mesh load
#   E02 nosp_ex_fibonacci_orbit  Camera & Rig     orbit sampling
#   E03 nosp_ex_camera_rays      Camera & Rig     ray generation
#
# Each example is `<example>.cpp` (main + the thin Raylib view) on top of a
# window-free model in `src/render/example/models/`, which drives the REAL
# production module (MeshAsset, OrbitRig, ViewpointMetricProfiler, TraversalKernel,
# BruteForceIndex) and registers the invariants `--verify` walks.
#
# WHY THE MODEL SOURCES ARE LISTED EXPLICITLY. CMakeLists.txt excludes
# `src/render/example/` from NOSP_CORE_SOURCES, so the models are not in the
# core-engine glob and cannot be picked up implicitly. There is deliberately no
# "models" static library: each target compiles the same model translation unit
# it uses, so the example, its unit test and the core engine cannot drift apart
# through a stale library.
#
# This fragment is included by the glob at the end of CMakeLists.txt, so nothing
# in CMakeLists.txt has to change. Every block is guarded by if(EXISTS ...), so a
# checkout that has only some of the three examples still configures cleanly.
# =============================================================================

set(_nosp_e01_e03_models "${CMAKE_CURRENT_SOURCE_DIR}/src/render/example/models")
set(_nosp_e01_e03_tests "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/examples")

# -----------------------------------------------------------------------------
# The framework's strict warning set, applied to every target this fragment
# creates, so a warning regression is visible at build time. This is a local copy
# on purpose: 10_example_framework.cmake owns its own and this fragment must not
# edit it. The vendored raylib headers are consumed as SYSTEM headers, exactly as
# 10_example_framework.cmake does, so third-party warnings never enter the budget.
# -----------------------------------------------------------------------------
function(_nosp_e01_e03_tighten target)
    if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
        target_compile_options(${target} PRIVATE -Wall -Wextra)
    endif()
    if(MINGW)
        # `%zu` is how this repository prints `size_t`; selecting MinGW's ANSI
        # stdio makes the format checker and the runtime agree on C99 semantics.
        target_compile_definitions(${target} PRIVATE __USE_MINGW_ANSI_STDIO=1)
    endif()
    if(EXISTS "${CMAKE_SOURCE_DIR}/external/raylib/src")
        target_include_directories(${target} SYSTEM PRIVATE
            "${CMAKE_SOURCE_DIR}/external/raylib/src")
    endif()
endfunction()

# Model unit tests all land in the build's tests/ directory and run from the
# source root (so `external/3d/bunny.obj.txt` resolves through MeshAsset).
function(_nosp_e01_e03_add_test target ctest_name)
    set_target_properties(${target} PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests"
        RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/tests"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/tests"
        RUNTIME_OUTPUT_DIRECTORY_RELWITHDEBINFO "${CMAKE_BINARY_DIR}/tests"
        RUNTIME_OUTPUT_DIRECTORY_MINSIZEREL "${CMAKE_BINARY_DIR}/tests"
    )
    add_test(NAME ${ctest_name} COMMAND ${target}
             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endfunction()

# =============================================================================
# E01 -- nosp_ex_mesh_asset (Data Collection, ORDER 100)
# =============================================================================
if(TARGET nosp_example_framework
   AND EXISTS "${_nosp_e01_e03_models}/MeshAssetModel.cpp")

    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/examples/data_collection/MeshAssetExample.cpp")
        nosp_add_example(nosp_ex_mesh_asset
            CATEGORY "Data Collection"
            TITLE "E01 Mesh Asset Load"
            SUMMARY "Stage-by-stage mesh load of the pinned Stanford Bunny: file read, SHA-256 identity against kBunnyAssetSha256, OBJ parse counts, triangle soup, AABB and bounding sphere, each revealed one delay-stepped step at a time and checked live by its own invariants."
            KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
            ORDER 100
            EXAMPLE_ID E01
            SOURCES
                src/examples/data_collection/MeshAssetExample.cpp
                src/render/example/models/MeshAssetModel.cpp
                src/spatial/DatasetProvenance.cpp
            LIBS nosp_example_framework raylib
            VERIFY
        )
        _nosp_e01_e03_tighten(nosp_ex_mesh_asset)
    endif()

    if(NOSP_BUILD_TESTS AND EXISTS "${_nosp_e01_e03_tests}/test_mesh_asset_model.cpp")
        add_executable(nosp_mesh_asset_model_tests
            tests/render/examples/test_mesh_asset_model.cpp
            src/render/example/models/MeshAssetModel.cpp
            src/spatial/DatasetProvenance.cpp
        )
        target_link_libraries(nosp_mesh_asset_model_tests PRIVATE nosp_example_framework)
        _nosp_e01_e03_tighten(nosp_mesh_asset_model_tests)
        _nosp_e01_e03_add_test(nosp_mesh_asset_model_tests mesh_asset_model)
    endif()
endif()

# =============================================================================
# E02 -- nosp_ex_fibonacci_orbit (Camera & Rig, ORDER 200)
# =============================================================================
if(TARGET nosp_example_framework
   AND EXISTS "${_nosp_e01_e03_models}/FibonacciOrbitModel.cpp")

    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/examples/camera_rig/FibonacciOrbitExample.cpp")
        nosp_add_example(nosp_ex_fibonacci_orbit
            CATEGORY "Camera & Rig"
            TITLE "E02 Fibonacci Orbit Sampling"
            SUMMARY "The real OrbitRig sampler one step at a time: raw golden-angle poses appearing per pose, the annealed repulsion relaxation per iteration with a growing minimum-spacing graph, and a camera tour of every final pose in order with an inset view through it."
            KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
            ORDER 200
            EXAMPLE_ID E02
            SOURCES
                src/examples/camera_rig/FibonacciOrbitExample.cpp
                src/render/example/models/FibonacciOrbitModel.cpp
                src/camera/OrbitRig.cpp
            LIBS nosp_example_framework raylib
            VERIFY
        )
        _nosp_e01_e03_tighten(nosp_ex_fibonacci_orbit)
        if(NOSP_BUILD_TESTS)
            # The tour level renders its inset to a texture inside the frame;
            # BeginTextureMode resets the matrix, so this is the path most
            # likely to break the HUD scale. hud_scale_<target> covers level 0 only.
            add_test(NAME hud_scale_tour_nosp_ex_fibonacci_orbit
                COMMAND nosp_ex_fibonacci_orbit --step-level 2 --smoke 30 --window 2560x1440
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
            )
            set_tests_properties(hud_scale_tour_nosp_ex_fibonacci_orbit PROPERTIES
                TIMEOUT 180
                LABELS "smoke;examples;gui"
                PASS_REGULAR_EXPRESSION "SMOKE OK"
                FAIL_REGULAR_EXPRESSION "HUD matrix leak"
            )
        endif()
    endif()

    if(NOSP_BUILD_TESTS AND EXISTS "${_nosp_e01_e03_tests}/test_fibonacci_orbit_model.cpp")
        add_executable(nosp_fibonacci_orbit_model_tests
            tests/render/examples/test_fibonacci_orbit_model.cpp
            src/render/example/models/FibonacciOrbitModel.cpp
            src/camera/OrbitRig.cpp
        )
        target_link_libraries(nosp_fibonacci_orbit_model_tests PRIVATE nosp_example_framework)
        _nosp_e01_e03_tighten(nosp_fibonacci_orbit_model_tests)
        _nosp_e01_e03_add_test(nosp_fibonacci_orbit_model_tests fibonacci_orbit_model)
    endif()
endif()

# =============================================================================
# E03 -- nosp_ex_camera_rays (Camera & Rig, ORDER 300)
# =============================================================================
if(TARGET nosp_example_framework
   AND EXISTS "${_nosp_e01_e03_models}/CameraRaysModel.cpp")

    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/examples/camera_rig/CameraRaysExample.cpp")
        nosp_add_example(nosp_ex_camera_rays
            CATEGORY "Camera & Rig"
            TITLE "E03 Camera Ray Generation"
            SUMMARY "The M x M camera ray grid from ViewpointMetricProfiler::GenerateRayGrid emitted row by row and ray by ray, with the camera basis, the frustum, green hits versus grey misses and hit-point markers, every revealed ray checked against the brute-force oracle and the BruteForceIndex visible set."
            KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
            ORDER 300
            EXAMPLE_ID E03
            SOURCES
                src/examples/camera_rig/CameraRaysExample.cpp
                src/render/example/models/CameraRaysModel.cpp
                src/camera/OrbitRig.cpp
                src/camera/ViewpointMetricProfiler.cpp
                src/spatial/TraversalKernel.cpp
                src/spatial/SplitConstrainedBuilder.cpp
                src/spatial/MeshSplitter.cpp
                src/spatial/BruteForceIndex.cpp
            LIBS nosp_example_framework raylib
            VERIFY
        )
        _nosp_e01_e03_tighten(nosp_ex_camera_rays)
    endif()

    if(NOSP_BUILD_TESTS AND EXISTS "${_nosp_e01_e03_tests}/test_camera_rays_model.cpp")
        add_executable(nosp_camera_rays_model_tests
            tests/render/examples/test_camera_rays_model.cpp
            src/render/example/models/CameraRaysModel.cpp
            src/camera/OrbitRig.cpp
            src/camera/ViewpointMetricProfiler.cpp
            src/spatial/TraversalKernel.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/BruteForceIndex.cpp
        )
        target_link_libraries(nosp_camera_rays_model_tests PRIVATE nosp_example_framework)
        _nosp_e01_e03_tighten(nosp_camera_rays_model_tests)
        _nosp_e01_e03_add_test(nosp_camera_rays_model_tests camera_rays_model)
    endif()
endif()
