# Playground idea 58: classifier wall clock.
# Plan: .ignore/implementation/plan_classifier_wall_clock.md.
# Engine code (nosp_core) is linked, never copied or edited. No GLOB.
#
# Why C++: nosp_cost_basis_audit has the uncounted wall-clock kernel, but its CLI and RunCostBasisAudit
# time only (view, candidate) pairs they draw at random, and never the SAH tree. This small tool times the
# (view, tree) rows it is given with the same kernel and loop, and edits nothing there.
# src/tools/PowerStatusWin.cpp is compiled in place, as nosp_cost_basis_audit does, for the AC check.

# All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to build/tests,
# and the per-config property wins over the plain one.
add_executable(cwc_arm_timer
    src/cwc_arm_timer.cpp
    ${CMAKE_SOURCE_DIR}/src/tools/PowerStatusWin.cpp)
target_include_directories(cwc_arm_timer PRIVATE ${CMAKE_SOURCE_DIR}/src/tools)
target_link_libraries(cwc_arm_timer PRIVATE nosp_core nosp_warnings)
set_target_properties(cwc_arm_timer PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

if(NOSP_BUILD_TESTS)
    # The tool is tested from pytest against idea 56's recorded per-view costs: there is no C++ library to link.
    set(_cwc_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    if(EXISTS "${_cwc_python}")
        add_test(NAME cwc_flow_py COMMAND "${_cwc_python}" -m pytest -q -p no:cacheprovider "${CMAKE_CURRENT_SOURCE_DIR}/../tests")
        set_tests_properties(cwc_flow_py PROPERTIES LABELS cwc TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
