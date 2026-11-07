# Playground idea 62: idea 56's classifier on re-jittered rays.
# Plan: .ignore/implementation/plan_passing_ideas_confirmations.md.
# Engine code (nosp_core) is linked, never copied or edited. No GLOB.
#
# Why C++: nosp_pred_eval and idea 58's cwc_arm_timer both trace the label grid (jitter 0) only. This small
# tool builds the same (view, tree) rows and counts them on ray grids with other jitter seeds.

# All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to build/tests,
# and the per-config property wins over the plain one.
add_executable(rjr_scorer src/rjr_scorer.cpp)
target_link_libraries(rjr_scorer PRIVATE nosp_core nosp_warnings)
set_target_properties(rjr_scorer PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

if(NOSP_BUILD_TESTS)
    # The flow's arithmetic is tested from pytest; the tool itself is checked in every run against idea 56's
    # recorded per-view costs (jitter 0 must reproduce them bit for bit).
    set(_rjr_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    if(EXISTS "${_rjr_python}")
        add_test(NAME rjr_flow_py COMMAND "${_rjr_python}" -m pytest -q -p no:cacheprovider "${CMAKE_CURRENT_SOURCE_DIR}/../tests")
        set_tests_properties(rjr_flow_py PROPERTIES LABELS rjr TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
