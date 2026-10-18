# =============================================================================
# HudLayout tests (plan_example_hud_overlay_layout.md Stage 3)
# =============================================================================
# Three headless-or-smoke test executables on top of nosp_example_framework
# (which already compiles src/render/example/HudLayout.cpp via its glob):
#
#   hud_layout             the resolution x visibility grid + FitText (U)
#   example_overlay_layout the per-example overlay collision grid (G)
#   font_calibration       the default-font advance bound, labelled smoke (V)
#
# This fragment is included by the glob at the end of CMakeLists.txt, so nothing
# in CMakeLists.txt has to change. It is a no-op unless the framework library and
# the sources are present.
# =============================================================================

set(_nosp_hud_tests "${CMAKE_CURRENT_SOURCE_DIR}/tests/render")

if(TARGET nosp_example_framework AND NOSP_BUILD_TESTS)
    enable_testing()

    # The framework's strict warning set, applied to the new tests (a local copy,
    # like the other cmake/examples/*.cmake fragments). The vendored raylib header
    # is consumed as a SYSTEM header so third-party warnings never enter the budget.
    function(_nosp_hud_tighten target)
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

    function(_nosp_hud_add_test target ctest_name source)
        if(NOT EXISTS "${source}")
            return()
        endif()
        add_executable(${target} "${source}")
        target_link_libraries(${target} PRIVATE nosp_example_framework)
        _nosp_hud_tighten(${target})
        set_target_properties(${target} PROPERTIES
            RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests"
            RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/tests"
            RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/tests"
            RUNTIME_OUTPUT_DIRECTORY_RELWITHDEBINFO "${CMAKE_BINARY_DIR}/tests"
            RUNTIME_OUTPUT_DIRECTORY_MINSIZEREL "${CMAKE_BINARY_DIR}/tests"
        )
        # Run from the source root so the calibration JSON path resolves.
        add_test(NAME ${ctest_name} COMMAND ${target}
                 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endfunction()

    _nosp_hud_add_test(nosp_hud_layout_tests hud_layout
        "${_nosp_hud_tests}/test_hud_layout.cpp")

    _nosp_hud_add_test(nosp_example_overlay_layout_tests example_overlay_layout
        "${_nosp_hud_tests}/examples/test_example_overlay_layout.cpp")

    _nosp_hud_add_test(nosp_font_calibration_tests font_calibration
        "${_nosp_hud_tests}/test_font_calibration.cpp")
    if(TARGET nosp_font_calibration_tests)
        # gui: the test calls InitWindow(64, 64) to measure the default font.
        set_tests_properties(font_calibration PROPERTIES LABELS "smoke;gui")
    endif()

    _nosp_hud_add_test(nosp_panel_text_fitting_tests panel_text_fitting
        "${_nosp_hud_tests}/test_panel_text_fitting.cpp")
endif()
