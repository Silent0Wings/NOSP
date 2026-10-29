# =============================================================================
# Pipeline-stage examples E04-E06 (plan_pipeline_stage_examples.md section 1.2)
# =============================================================================
# Three delay-stepped, self-verifying architectural snapshots over the shared
# step-player framework:
#
#   E04 nosp_ex_candidate_sweep           Spatial Indexing  ORDER 400
#   E05 nosp_ex_forced_build_and_traverse Spatial Indexing  ORDER 500
#   E06 nosp_ex_collection_loop           Data Collection   ORDER 600
#
# Each example is a thin view + main() over a window-free model in
# src/render/example/models/, which is where the REAL code path is called
# (OptimalSliceEvaluator / SplitConstrainedBuilder / TraversalKernel /
# BatchDataCollector). `src/render/example/` is excluded from the core source
# glob, so every module a model calls must be listed here explicitly; there is no
# implicit pick-up. The model unit tests link the same module set plus
# nosp_example_framework (for StepPlayer / InvariantRegistry).
#
# This fragment is included by the glob at the end of CMakeLists.txt, so nothing
# in CMakeLists.txt has to change. It is a no-op unless every source it owns is
# present, so a checkout that has not landed them still configures cleanly.
# =============================================================================

set(_nosp_e0406_example_dir "${CMAKE_CURRENT_SOURCE_DIR}/src/examples")
set(_nosp_e0406_model_dir "${CMAKE_CURRENT_SOURCE_DIR}/src/render/example/models")
set(_nosp_e0406_test_dir "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/examples")
set(_nosp_e0406_src_dir "${CMAKE_CURRENT_SOURCE_DIR}/src")

if(EXISTS "${_nosp_e0406_example_dir}/spatial_indexing/CandidateSweepExample.cpp"
   AND EXISTS "${_nosp_e0406_example_dir}/spatial_indexing/ForcedBuildTraverseExample.cpp"
   AND EXISTS "${_nosp_e0406_example_dir}/data_collection/CollectionLoopExample.cpp"
   AND EXISTS "${_nosp_e0406_model_dir}/CandidateSweepModel.cpp"
   AND EXISTS "${_nosp_e0406_model_dir}/ForcedBuildTraverseModel.cpp"
   AND EXISTS "${_nosp_e0406_model_dir}/CollectionLoopModel.cpp")

    # -------------------------------------------------------------------------
    # The real modules the three models drive. Listed once and reused by the
    # example targets and the model unit tests, so the two can never disagree
    # about what "the real code path" is.
    # -------------------------------------------------------------------------
    set(_nosp_e0406_modules
        "${_nosp_e0406_src_dir}/render/MeshAsset.cpp"
        "${_nosp_e0406_src_dir}/camera/OrbitRig.cpp"
        "${_nosp_e0406_src_dir}/camera/ViewpointMetricProfiler.cpp"
        "${_nosp_e0406_src_dir}/spatial/SplitFamily.cpp"
        "${_nosp_e0406_src_dir}/spatial/OptimalSliceEvaluator.cpp"
        "${_nosp_e0406_src_dir}/spatial/MeshSplitter.cpp"
        "${_nosp_e0406_src_dir}/spatial/SplitConstrainedBuilder.cpp"
        "${_nosp_e0406_src_dir}/spatial/TraversalKernel.cpp"
        "${_nosp_e0406_src_dir}/spatial/ViewAlignedSplitter.cpp"
        "${_nosp_e0406_src_dir}/spatial/BatchDataCollector.cpp"
        "${_nosp_e0406_src_dir}/camera/OrbitTrajectory.cpp"
        "${_nosp_e0406_src_dir}/spatial/FamilyDatasetFile.cpp"
        "${_nosp_e0406_src_dir}/spatial/DatasetProvenance.cpp"
    )

    # New code with no legacy warning budget: strict warnings on every target
    # this fragment creates, so a regression is visible at build time. The
    # vendored raylib headers are consumed as SYSTEM headers (`raymath.h` trips
    # -Wmissing-field-initializers in third-party code), and MinGW gets
    # __USE_MINGW_ANSI_STDIO so `%zu` in the narration is checked against the
    # ANSI stdio the runtime actually implements.
    function(_nosp_e0406_tighten target)
        if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
            target_compile_options(${target} PRIVATE -Wall -Wextra)
        endif()
        if(MINGW)
            target_compile_definitions(${target} PRIVATE __USE_MINGW_ANSI_STDIO=1)
        endif()
        if(EXISTS "${CMAKE_SOURCE_DIR}/external/raylib/src")
            target_include_directories(${target} SYSTEM PRIVATE
                "${CMAKE_SOURCE_DIR}/external/raylib/src")
        endif()
    endfunction()

    # -------------------------------------------------------------------------
    # E04 -- candidate scoring for one pose.
    # -------------------------------------------------------------------------
    nosp_add_example(nosp_ex_candidate_sweep
        CATEGORY "Spatial Indexing"
        TITLE "Candidate Sweep (E04)"
        SUMMARY "Delay-stepped candidate scoring for one orbit pose. The real OptimalSliceEvaluator cost vector grows point by point against the SAH reference line, the production degenerate-split guard flashes on rejection, and every recomputed cost is checked bit-for-bit against bunny_dataset_5000.nospds. split-family-registry is reported unavailable rather than substituted."
        KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
        ORDER 400
        EXAMPLE_ID E04
        SOURCES
            src/examples/spatial_indexing/CandidateSweepExample.cpp
            src/render/example/models/CandidateSweepModel.cpp
            ${_nosp_e0406_modules}
        LIBS nosp_example_framework raylib
        VERIFY
    )
    _nosp_e0406_tighten(nosp_ex_candidate_sweep)

    # -------------------------------------------------------------------------
    # E05 -- forced-root build + instrumented traversal.
    # -------------------------------------------------------------------------
    nosp_add_example(nosp_ex_forced_build_and_traverse
        CATEGORY "Spatial Indexing"
        TITLE "Forced Build & Traverse (E05)"
        SUMMARY "What a BVH costs a camera, and whether a forced root plane changes it. Level 1: one of E04's 16 poses traced row by row (64x64 rays), each ray coloured by its cost, a heat map of the image, and the sum checked bit-for-bit against the scorer. Level 2: the same rays through the SAH tree vs the tree with the pose's best root plane (E04's winner): three heat maps (SAH | best | difference). Level 3: the pose's costliest ray walked node by node against the production kernel and brute force. Level 4: the forced tree built one depth at a time."
        KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
        ORDER 500
        EXAMPLE_ID E05
        SOURCES
            src/examples/spatial_indexing/ForcedBuildTraverseExample.cpp
            src/render/example/models/ForcedBuildTraverseModel.cpp
            ${_nosp_e0406_modules}
        LIBS nosp_example_framework raylib
        VERIFY
    )
    _nosp_e0406_tighten(nosp_ex_forced_build_and_traverse)

    # -------------------------------------------------------------------------
    # E06 -- the full per-pose collection loop (absorbs collection-flow-viewer).
    # -------------------------------------------------------------------------
    nosp_add_example(nosp_ex_collection_loop
        CATEGORY "Data Collection"
        TITLE "Collection Loop (E06)"
        SUMMARY "Delay-stepped per-pose collection loop (rays, SAH baseline, candidates, record) with a running CRC. The live record is rebuilt from the same functions BatchDataCollector uses and must memcmp-equal the record the real collector wrote, with a parity badge per pose in replay mode."
        KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
        ORDER 600
        EXAMPLE_ID E06
        SOURCES
            src/examples/data_collection/CollectionLoopExample.cpp
            src/render/example/models/CollectionLoopModel.cpp
            ${_nosp_e0406_modules}
        LIBS nosp_example_framework raylib
        VERIFY
    )
    _nosp_e0406_tighten(nosp_ex_collection_loop)

    # -------------------------------------------------------------------------
    # Model unit tests: the same invariants without a window, plus the HTP rows
    # e04_cost_equals_dataset, e05_slot_contract_visible and
    # e06_live_equals_collector.
    # -------------------------------------------------------------------------
    if(NOSP_BUILD_TESTS AND TARGET nosp_example_framework)
        enable_testing()

        function(_nosp_e0406_add_model_test target ctest_name source model_source)
            add_executable(${target} "${source}" "${model_source}" ${_nosp_e0406_modules})
            target_link_libraries(${target} PRIVATE nosp_example_framework raylib)
            if(WIN32)
                target_link_libraries(${target} PRIVATE winmm)
            endif()
            _nosp_e0406_tighten(${target})
            set_target_properties(${target} PROPERTIES
                RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_RELWITHDEBINFO "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_MINSIZEREL "${CMAKE_BINARY_DIR}/tests"
            )
            # Run from the source root so external/3d/bunny.obj.txt resolves.
            add_test(NAME ${ctest_name} COMMAND ${target}
                     WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
            set_tests_properties(${ctest_name} PROPERTIES TIMEOUT 1800 LABELS "examples;model")
        endfunction()

        _nosp_e0406_add_model_test(nosp_candidate_sweep_model_tests candidate_sweep_model
            "${_nosp_e0406_test_dir}/test_candidate_sweep_model.cpp"
            "${_nosp_e0406_model_dir}/CandidateSweepModel.cpp")

        _nosp_e0406_add_model_test(nosp_forced_build_model_tests forced_build_model
            "${_nosp_e0406_test_dir}/test_forced_build_model.cpp"
            "${_nosp_e0406_model_dir}/ForcedBuildTraverseModel.cpp")

        _nosp_e0406_add_model_test(nosp_collection_loop_model_tests collection_loop_model
            "${_nosp_e0406_test_dir}/test_collection_loop_model.cpp"
            "${_nosp_e0406_model_dir}/CollectionLoopModel.cpp")

        # Every E06 process writes the SAME collector output
        # (build/e06_live/collection_loop.nospds) and reads it back for the CRC and
        # parity checks. In parallel, one test could read it while another was
        # rewriting it: an intermittent collection_loop_model failure under -j4
        # (2026-10-17, made likelier by the added hud_scale_ test). Serialize them.
        set(_nosp_e06_writers collection_loop_model)
        foreach(_t smoke_nosp_ex_collection_loop verify_nosp_ex_collection_loop
                   hud_scale_nosp_ex_collection_loop)
            if(TEST ${_t})
                list(APPEND _nosp_e06_writers ${_t})
            endif()
        endforeach()
        set_tests_properties(${_nosp_e06_writers} PROPERTIES RESOURCE_LOCK e06_live_dataset)

        # section-i artifact-overrides: E06 --dataset replays a given .nospds; a
        # missing one exits 2 with no fallback to the default dataset.
        if(TARGET nosp_ex_collection_loop)
            add_test(NAME verify_nosp_ex_collection_loop_dataset_override
                COMMAND nosp_ex_collection_loop --verify-all-levels
                        --dataset "${CMAKE_BINARY_DIR}/fixtures/e09/bunny_fixture.nospds"
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
            set_tests_properties(verify_nosp_ex_collection_loop_dataset_override PROPERTIES
                FIXTURES_REQUIRED e09_bound_run RESOURCE_LOCK e06_live_dataset
                PASS_REGULAR_EXPRESSION "VERIFY OK" TIMEOUT 900 LABELS "verify;examples")
            add_test(NAME e06_dataset_override_missing_no_fallback
                COMMAND nosp_ex_collection_loop --verify-all-levels
                        --dataset "${CMAKE_BINARY_DIR}/fixtures/e09/absent.nospds"
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
            set_tests_properties(e06_dataset_override_missing_no_fallback PROPERTIES
                RESOURCE_LOCK e06_live_dataset
                PASS_REGULAR_EXPRESSION "no fallback to the default dataset" FAIL_REGULAR_EXPRESSION "VERIFY OK"
                LABELS "verify;examples")
        endif()
    endif()

endif()
