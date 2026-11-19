# =============================================================================
# test-scene-generator + neural-index-demo-bunny-instances test targets
# (plan_test_scene_generator.md, plan_neural_index_demo_bunny_instances.md)
# =============================================================================
# Two window-free test executables, registered here (not in CMakeLists.txt) so a
# new feature never has to edit the main file:
#
#   nosp_scene_generator_tests         -- SceneGenerator determinism, world AABBs,
#                                         scale presets and binary IO.
#   nosp_neural_index_demo_scene_tests -- BuildBunnyInstanceScene, CompareVisibleSets,
#                                         NOSPNeuralIndex-vs-BruteForceIndex parity
#                                         and the zero-allocation hot path.
#
# Both run from the source root so `external/3d/bunny.obj.txt` resolves through
# MeshAsset, exactly as the demos do. Included by the glob at the end of
# CMakeLists.txt, so nothing in CMakeLists.txt has to change for the tests.
# =============================================================================

# -----------------------------------------------------------------------------
# Strict warnings for the new test targets: -Wall -Wextra, `%zu`-safe stdio, and
# the vendored raylib headers consumed as SYSTEM so their warnings never enter
# the budget. Local copy on purpose (same shape as the other fragments).
# -----------------------------------------------------------------------------
function(_nosp_24_tighten target)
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

function(_nosp_24_add_test target ctest_name)
    set_target_properties(${target} PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests"
        RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/tests"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/tests"
        RUNTIME_OUTPUT_DIRECTORY_RELWITHDEBINFO "${CMAKE_BINARY_DIR}/tests"
        RUNTIME_OUTPUT_DIRECTORY_MINSIZEREL "${CMAKE_BINARY_DIR}/tests"
    )
    add_test(NAME ${ctest_name} COMMAND ${target}
             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(${ctest_name} PROPERTIES TIMEOUT 600)
endfunction()

if(NOSP_BUILD_TESTS)
    enable_testing()

    # -------------------------------------------------------------------------
    # Scene generator test suite (test-scene-generator)
    # -------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark/test_scene_generator.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/benchmark/SceneGenerator.cpp")
        add_executable(nosp_scene_generator_tests
            tests/benchmark/test_scene_generator.cpp
            src/benchmark/SceneGenerator.cpp
        )
        target_include_directories(nosp_scene_generator_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_scene_generator_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_scene_generator_tests PRIVATE raylib)
        _nosp_24_tighten(nosp_scene_generator_tests)
        _nosp_24_add_test(nosp_scene_generator_tests scene_generator)
    endif()

    # -------------------------------------------------------------------------
    # Neural-index demo scene test suite (neural-index-demo-bunny-instances)
    # -------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_neural_index_demo_scene.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/benchmark/SceneGenerator.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/render/MeshAsset.cpp")
        add_executable(nosp_neural_index_demo_scene_tests
            tests/spatial/test_neural_index_demo_scene.cpp
            tests/NoAllocTestHarness.cpp
            src/render/FrustumExtractor.cpp
            src/benchmark/SceneGenerator.cpp
            src/render/MeshAsset.cpp
            src/spatial/NOSPNeuralIndex.cpp
            src/spatial/BruteForceIndex.cpp
            # set-exact parity of the three baseline backends on the same
            # bunny-instance scene (runtime-latency-zero-alloc-bridge
            # `set-exact-parity`).
            src/spatial/UniformGridIndex.cpp
            src/spatial/OctreeIndex.cpp
            src/spatial/BVHIndex.cpp
            src/spatial/ViewAlignedSplitter.cpp
            src/spatial/MeshSplitter.cpp
            src/camera/OrbitRig.cpp
            src/camera/TrajectorySmoother.cpp
        )
        target_include_directories(nosp_neural_index_demo_scene_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_neural_index_demo_scene_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
            ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src
        )
        target_link_libraries(nosp_neural_index_demo_scene_tests PRIVATE raylib)
        _nosp_24_tighten(nosp_neural_index_demo_scene_tests)
        _nosp_24_add_test(nosp_neural_index_demo_scene_tests neural_index_demo_scene)
    endif()
endif()
