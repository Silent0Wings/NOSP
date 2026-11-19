# =============================================================================
# Example step-player framework (plan_example_step_player_framework.md)
# =============================================================================
# One static library (`nosp_example_framework`) carrying the delay-stepped,
# self-verifying example machinery, its four unit-test executables and the
# self-test example that proves smoke / verify / snapshot end to end.
#
# This fragment is included by the glob at the end of CMakeLists.txt, so nothing
# in CMakeLists.txt has to change. It is a no-op unless the framework sources are
# present, so a checkout that has not landed them still configures cleanly.
# =============================================================================

set(_nosp_fw_dir "${CMAKE_CURRENT_SOURCE_DIR}/src/render/example")
set(_nosp_fw_tests "${CMAKE_CURRENT_SOURCE_DIR}/tests/render")
set(_nosp_mesh_asset_src "${CMAKE_CURRENT_SOURCE_DIR}/src/render/MeshAsset.cpp")

if(EXISTS "${_nosp_fw_dir}/StepPlayer.cpp"
   AND EXISTS "${_nosp_fw_dir}/ExampleShell.cpp"
   AND EXISTS "${_nosp_fw_dir}/SceneDraw.cpp"
   AND EXISTS "${_nosp_fw_dir}/SceneDrawMath.cpp")

    # -------------------------------------------------------------------------
    # nosp_example_framework
    # -------------------------------------------------------------------------
    # Built from src/render/example/*.cpp (non-recursive: a later agent owns
    # src/render/example/models/** and compiles those into its own targets).
    file(GLOB _nosp_fw_sources CONFIGURE_DEPENDS "${_nosp_fw_dir}/*.cpp")
    # The self-test example owns main(); it belongs to its own executable, never
    # to the shared library, or every consumer would link a second main().
    list(FILTER _nosp_fw_sources EXCLUDE REGEX "FrameworkSelftestExample\\.cpp$")

    add_library(nosp_example_framework STATIC ${_nosp_fw_sources})

    # The shell resolves and validates the `--mesh` asset itself (the
    # no-synthetic-fallback rule is the shell's job), so the library must carry
    # the shared CPU mesh loader. Keeping it inside the library makes the library
    # self-contained for the examples that link it with nothing but `raylib`.
    if(EXISTS "${_nosp_mesh_asset_src}")
        target_sources(nosp_example_framework PRIVATE "${_nosp_mesh_asset_src}")
    endif()
    # shared-frustum-extractor (Stage 2 Item 3): every demo / example / model that
    # links this library gets the ONE camera->Frustum implementation.
    target_sources(nosp_example_framework PRIVATE
        "${CMAKE_CURRENT_SOURCE_DIR}/src/render/FrustumExtractor.cpp")

    # `external` is on the include path because raylib is vendored/fetched there
    # and examples include <raylib.h> the same way the rest of the repository
    # does. It is third-party and therefore SYSTEM (Stage 1 SYSTEM audit of
    # plan_strict_warning_flags_enforcement): PUBLIC, so every consumer of this
    # library also consumes it as SYSTEM and upstream diagnostics never enter
    # the first-party warning budget. The repository's own include/ stays a
    # normal include dir.
    target_include_directories(nosp_example_framework PUBLIC
        "${CMAKE_SOURCE_DIR}/include"
    )
    target_include_directories(nosp_example_framework SYSTEM PUBLIC
        "${CMAKE_SOURCE_DIR}/external"
    )
    target_link_libraries(nosp_example_framework PUBLIC raylib)
    if(WIN32)
        target_link_libraries(nosp_example_framework PUBLIC winmm)
    endif()

    # The framework is new code with no legacy warning budget: build it (and its
    # tests and example) with the strict warnings the repository's quality bar
    # asks for, so a regression is visible at build time.
    #
    # The vendored raylib headers are consumed as SYSTEM headers: `raymath.h`
    # (reached transitively through `nosp/Core.hpp`) trips
    # -Wmissing-field-initializers in third-party code that has no warning budget
    # of its own, and those warnings must not drown out this framework's.
    function(_nosp_fw_tighten target)
        if(CMAKE_CXX_COMPILER_ID MATCHES "GNU|Clang")
            target_compile_options(${target} PRIVATE -Wall -Wextra)
        endif()
        if(MINGW)
            # `%zu` is what the rest of the repository prints `size_t` with, and
            # both the MSYS2 UCRT runtime and MinGW's own ANSI stdio implement it.
            # GCC's -Wformat still checks against the MSVCRT archetype unless
            # MinGW's ANSI stdio is selected, which turns every `%zu` into a false
            # positive; selecting it makes the checker and the runtime agree on
            # C99 semantics.
            target_compile_definitions(${target} PRIVATE __USE_MINGW_ANSI_STDIO=1)
        endif()
        if(EXISTS "${CMAKE_SOURCE_DIR}/external/raylib/src")
            target_include_directories(${target} SYSTEM PRIVATE
                "${CMAKE_SOURCE_DIR}/external/raylib/src")
        endif()
    endfunction()

    _nosp_fw_tighten(nosp_example_framework)

    # -------------------------------------------------------------------------
    # Unit tests
    # -------------------------------------------------------------------------
    if(NOSP_BUILD_TESTS)
        enable_testing()

        function(_nosp_add_framework_test target ctest_name source)
            if(NOT EXISTS "${source}")
                return()
            endif()
            add_executable(${target} "${source}")
            target_link_libraries(${target} PRIVATE nosp_example_framework)
            _nosp_fw_tighten(${target})
            set_target_properties(${target} PROPERTIES
                RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_RELWITHDEBINFO "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_MINSIZEREL "${CMAKE_BINARY_DIR}/tests"
            )
            # Run from the source root so `external/3d/bunny.obj.txt` resolves
            # for the tests that go through ExampleShell's mesh resolution.
            add_test(NAME ${ctest_name} COMMAND ${target}
                     WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
        endfunction()

        _nosp_add_framework_test(nosp_step_player_tests step_player
            "${_nosp_fw_tests}/test_step_player.cpp")
        _nosp_add_framework_test(nosp_invariant_panel_tests invariant_panel
            "${_nosp_fw_tests}/test_invariant_panel.cpp")
        _nosp_add_framework_test(nosp_scene_draw_math_tests scene_draw_math
            "${_nosp_fw_tests}/test_scene_draw_math.cpp")

        # The allocation gate needs the harness' single definition TU alongside
        # the test's own main().
        if(EXISTS "${_nosp_fw_tests}/test_example_noalloc.cpp")
            add_executable(nosp_example_noalloc_tests
                "${_nosp_fw_tests}/test_example_noalloc.cpp"
                "${CMAKE_SOURCE_DIR}/tests/NoAllocTestHarness.cpp"
            )
            target_link_libraries(nosp_example_noalloc_tests PRIVATE nosp_example_framework)
            _nosp_fw_tighten(nosp_example_noalloc_tests)
            set_target_properties(nosp_example_noalloc_tests PROPERTIES
                RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_RELWITHDEBINFO "${CMAKE_BINARY_DIR}/tests"
                RUNTIME_OUTPUT_DIRECTORY_MINSIZEREL "${CMAKE_BINARY_DIR}/tests"
            )
            add_test(NAME example_noalloc COMMAND nosp_example_noalloc_tests
                     WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
        endif()
    endif()

    # -------------------------------------------------------------------------
    # Self-test example: proves delay-stepping, the narration and invariant
    # panels, snapshots and headless verification end to end. nosp_add_example
    # derives the smoke test (smoke_<target>) and, with VERIFY, the
    # verify_<target> test from this one declaration.
    # -------------------------------------------------------------------------
    if(EXISTS "${_nosp_fw_dir}/FrameworkSelftestExample.cpp")
        nosp_add_example(nosp_example_framework_selftest
            CATEGORY "Render Engine"
            TITLE "Example Framework Self-Test"
            SUMMARY "A toy step model that proves delay-stepping, the narration and invariant panels, snapshots and headless verification end to end."
            KEYS "SPACE pause  N/B step  + faster / - slower  [/] level  Home replay  End last  TAB panels  S snapshot  F11 fullscreen  H help  ESC quit"
            ORDER 50
            SOURCES src/render/example/FrameworkSelftestExample.cpp
            LIBS nosp_example_framework raylib
            VERIFY
        )
        _nosp_fw_tighten(nosp_example_framework_selftest)
    endif()

endif()
