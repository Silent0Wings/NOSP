# =============================================================================
# Pipeline-stage examples E07-E09 (plan_pipeline_stage_examples.md, stage 2)
# =============================================================================
# One delay-stepped, self-verifying architectural snapshot per pipeline piece:
#
#   E07 nosp_ex_split_gallery    Spatial Indexing        split families side by side
#   E08 nosp_ex_headroom_audit   Training & Evaluation   audit before training
#   E09 nosp_ex_training_replay  Training & Evaluation   training + export replay
#
# Each example is `<Example>.cpp` (main + the thin Raylib view) on top of a
# window-free model in `src/render/example/models/`, which drives the REAL
# production modules (OptimalSliceEvaluator, HeadroomAudit, DatasetProvenance,
# ViewpointRadar) and registers the invariants `--verify` walks.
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

set(_nosp_e07_e09_models "${CMAKE_CURRENT_SOURCE_DIR}/src/render/example/models")
set(_nosp_e07_e09_tests "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/examples")

# -----------------------------------------------------------------------------
# The framework's strict warning set, applied to every target this fragment
# creates. This is a local copy on purpose: 10_example_framework.cmake owns its
# own and this fragment must not edit it. The vendored raylib headers are
# consumed as SYSTEM headers, exactly as 10_example_framework.cmake does, so
# third-party warnings never enter the budget.
# -----------------------------------------------------------------------------
function(_nosp_e07_e09_tighten target)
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
# source root (so `.ignore/benchmark_results/...` and `tools/training/runs/`
# resolve through the models' repository-relative lookups).
function(_nosp_e07_e09_add_test target ctest_name)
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

# The real modules every candidate-scoring example compiles.
set(_nosp_e07_spatial_sources
    src/camera/OrbitRig.cpp
    src/camera/ViewpointMetricProfiler.cpp
    src/spatial/SplitFamily.cpp
    src/spatial/OptimalSliceEvaluator.cpp
    src/spatial/SplitConstrainedBuilder.cpp
    src/spatial/MeshSplitter.cpp
    src/spatial/ViewAlignedSplitter.cpp
    src/spatial/TraversalKernel.cpp
    src/spatial/BruteForceIndex.cpp
)

# =============================================================================
# E07 -- nosp_ex_split_gallery (Spatial Indexing, ORDER 700)
# =============================================================================
if(TARGET nosp_example_framework
   AND EXISTS "${_nosp_e07_e09_models}/SplitGalleryModel.cpp")

    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/examples/spatial_indexing/SplitGalleryExample.cpp")
        nosp_add_example(nosp_ex_split_gallery
            CATEGORY "Spatial Indexing"
            TITLE "E07 Split Gallery"
            SUMMARY "Split families side by side, one delay-stepped pose at a time: the real evaluator's candidate ranking and view-depth forward slide, plus a family gallery: one ranked tile per registry family (axis, view_depth, camera_frame, free_oriented, pca), each the registry's own score, with level 1 drawing each family's best plane."
            KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  ,/. scrub  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
            ORDER 700
            EXAMPLE_ID E07
            SOURCES
                src/examples/spatial_indexing/SplitGalleryExample.cpp
                src/render/example/models/SplitGalleryModel.cpp
                ${_nosp_e07_spatial_sources}
            LIBS nosp_example_framework raylib
            VERIFY
        )
        _nosp_e07_e09_tighten(nosp_ex_split_gallery)
    endif()

    if(NOSP_BUILD_TESTS AND EXISTS "${_nosp_e07_e09_tests}/test_split_gallery_model.cpp")
        add_executable(nosp_split_gallery_model_tests
            tests/render/examples/test_split_gallery_model.cpp
            src/render/example/models/SplitGalleryModel.cpp
            ${_nosp_e07_spatial_sources}
        )
        target_link_libraries(nosp_split_gallery_model_tests PRIVATE nosp_example_framework)
        _nosp_e07_e09_tighten(nosp_split_gallery_model_tests)
        _nosp_e07_e09_add_test(nosp_split_gallery_model_tests split_gallery_model)
    endif()
endif()

# =============================================================================
# E08 -- nosp_ex_headroom_audit (Training & Evaluation, ORDER 800)
# =============================================================================
if(TARGET nosp_example_framework
   AND EXISTS "${_nosp_e07_e09_models}/HeadroomAuditModel.cpp")

    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/examples/training_evaluation/HeadroomAuditExample.cpp")
        nosp_add_example(nosp_ex_headroom_audit
            CATEGORY "Training & Evaluation"
            TITLE "E08 Headroom Audit"
            SUMMARY "The audit that runs before training, view by view: the real AuditHeadroom rows (oracle, best constant, spatial median, random) against SAH, running means, an updating verdict, and each camera-distance shell checked against its own real reference CSV."
            KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
            ORDER 800
            EXAMPLE_ID E08
            SOURCES
                src/examples/training_evaluation/HeadroomAuditExample.cpp
                src/render/example/models/HeadroomAuditModel.cpp
                src/spatial/HeadroomAudit.cpp
                src/spatial/DatasetProvenance.cpp
            LIBS nosp_example_framework raylib
            VERIFY
        )
        _nosp_e07_e09_tighten(nosp_ex_headroom_audit)
    endif()

    if(NOSP_BUILD_TESTS AND EXISTS "${_nosp_e07_e09_tests}/test_headroom_audit_model.cpp")
        add_executable(nosp_headroom_audit_model_tests
            tests/render/examples/test_headroom_audit_model.cpp
            src/render/example/models/HeadroomAuditModel.cpp
            src/spatial/HeadroomAudit.cpp
            src/spatial/DatasetProvenance.cpp
        )
        target_link_libraries(nosp_headroom_audit_model_tests PRIVATE nosp_example_framework)
        _nosp_e07_e09_tighten(nosp_headroom_audit_model_tests)
        _nosp_e07_e09_add_test(nosp_headroom_audit_model_tests headroom_audit_model)
    endif()
endif()

# =============================================================================
# E09 -- nosp_ex_training_replay (Training & Evaluation, ORDER 900)
# =============================================================================
if(TARGET nosp_example_framework
   AND EXISTS "${_nosp_e07_e09_models}/TrainingReplayModel.cpp")

    # A genuinely BOUND run for E09's CTests (audit_20261006-182259, B4): every
    # checked-in run is unbound (UNBOUND_RUNS.md) and must show red, so the
    # verify test gets a run produced by real datagen + real training. Missing
    # prerequisites fail configuration loudly -- never a green-by-skip.
    set(_nosp_e09_venv_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    if(NOT EXISTS "${_nosp_e09_venv_python}")
        set(_nosp_e09_venv_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/bin/python")
    endif()
    set(_nosp_e09_fixture_dir "${CMAKE_BINARY_DIR}/fixtures/e09")
    set(_nosp_e09_bound_run "${_nosp_e09_fixture_dir}/bound_run")
    if(NOSP_BUILD_TESTS)
        if(NOT EXISTS "${_nosp_e09_venv_python}" OR NOT TARGET nosp_datagen)
            message(FATAL_ERROR
                "NOSP E09: the bound-run fixture needs tools/training/.venv (with torch) and the "
                "nosp_datagen target. Create the venv (scripts/setup/setup_dependencies.ps1 -TrainingVenv) or "
                "configure with -DNOSP_BUILD_TESTS=OFF.")
        endif()
        add_test(NAME e09_bound_run_fixture
            COMMAND "${_nosp_e09_venv_python}"
                    "${CMAKE_SOURCE_DIR}/tools/training/make_bound_run_fixture.py"
                    --datagen $<TARGET_FILE:nosp_datagen>
                    --out "${_nosp_e09_fixture_dir}"
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        )
        set_tests_properties(e09_bound_run_fixture PROPERTIES
            FIXTURES_SETUP e09_bound_run
            TIMEOUT 900
            LABELS "fixture;examples")

        # section-i artifact-overrides: E08 --dataset / --audit-csv on the 40-view
        # fixture (its audit CSV is made here; exit 5 = NOTHING TO LEARN is fine).
        if(TARGET nosp_headroom_audit AND TARGET nosp_ex_headroom_audit)
            add_test(NAME e08_override_audit_fixture
                COMMAND nosp_headroom_audit --dataset "${_nosp_e09_fixture_dir}/bunny_fixture.nospds"
                        --out "${_nosp_e09_fixture_dir}/bunny_fixture_audit"
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
            set_tests_properties(e08_override_audit_fixture PROPERTIES
                FIXTURES_REQUIRED e09_bound_run FIXTURES_SETUP e08_override_csv
                PASS_REGULAR_EXPRESSION "report: " TIMEOUT 300 LABELS "fixture;examples")
            add_test(NAME verify_nosp_ex_headroom_audit_override
                COMMAND nosp_ex_headroom_audit --verify-all-levels
                        --dataset "${_nosp_e09_fixture_dir}/bunny_fixture.nospds"
                        --audit-csv "${_nosp_e09_fixture_dir}/bunny_fixture_audit.csv"
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
            set_tests_properties(verify_nosp_ex_headroom_audit_override PROPERTIES
                FIXTURES_REQUIRED "e09_bound_run;e08_override_csv" PASS_REGULAR_EXPRESSION "VERIFY OK"
                TIMEOUT 900 LABELS "verify;examples")
            add_test(NAME e08_override_missing_no_fallback
                COMMAND nosp_ex_headroom_audit --verify-all-levels
                        --dataset "${CMAKE_BINARY_DIR}/fixtures/e09/absent.nospds"
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
            set_tests_properties(e08_override_missing_no_fallback PROPERTIES
                PASS_REGULAR_EXPRESSION "no fallback to the default dataset" FAIL_REGULAR_EXPRESSION "VERIFY OK"
                LABELS "verify;examples")
        endif()
    endif()

    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/examples/training_evaluation/TrainingReplayExample.cpp")
        nosp_add_example(nosp_ex_training_replay
            CATEGORY "Training & Evaluation"
            TITLE "E09 Training Replay"
            SUMMARY "Training and export replay from a real run directory: the run's own metrics.csv curve growing epoch by epoch (or an explicit 'unavailable: no per-epoch metrics in this run'), held-out predictions against dataset labels on the Lambert viewpoint radar, and a dataset -> run -> ONNX provenance badge that goes red for an unbound run."
            KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
            ORDER 900
            EXAMPLE_ID E09
            SOURCES
                src/examples/training_evaluation/TrainingReplayExample.cpp
                src/render/example/models/TrainingReplayModel.cpp
                src/render/ViewpointRadar.cpp
                src/spatial/DatasetProvenance.cpp
            LIBS nosp_example_framework raylib
            VERIFY
            VERIFY_ARGS --run-dir "${_nosp_e09_bound_run}"
            VERIFY_FIXTURES e09_bound_run
        )
        _nosp_e07_e09_tighten(nosp_ex_training_replay)
    endif()

    if(NOSP_BUILD_TESTS AND EXISTS "${_nosp_e07_e09_tests}/test_training_replay_model.cpp")
        add_executable(nosp_training_replay_model_tests
            tests/render/examples/test_training_replay_model.cpp
            src/render/example/models/TrainingReplayModel.cpp
            src/render/ViewpointRadar.cpp
            src/spatial/DatasetProvenance.cpp
        )
        target_link_libraries(nosp_training_replay_model_tests PRIVATE nosp_example_framework)
        _nosp_e07_e09_tighten(nosp_training_replay_model_tests)
        _nosp_e07_e09_add_test(nosp_training_replay_model_tests training_replay_model)
        # Same suite plus the bound-run block (argv[1] = the fixture run).
        add_test(NAME training_replay_model_bound
            COMMAND nosp_training_replay_model_tests "${_nosp_e09_bound_run}"
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
        set_tests_properties(training_replay_model_bound PROPERTIES
            FIXTURES_REQUIRED e09_bound_run
            TIMEOUT 300)
    endif()
endif()
