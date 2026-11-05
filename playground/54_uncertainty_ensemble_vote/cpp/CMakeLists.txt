# Playground idea 54: uncertainty ensemble vote.
# Plan: .ignore/implementation/plan_uncertainty_ensemble_vote.md.
# Engine code (nosp_core) is linked, never copied or edited. No GLOB.
#
# Why C++: a voted tree's nodes leave the label tree's path, so nosp_hier_datagen's file has no
# sweep for them. This small tool calls HierarchicalLabeler on such a node and edits nothing.

# All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to build/tests,
# and the per-config property wins over the plain one.
add_executable(uev_node_sweep src/uev_node_sweep.cpp)
target_link_libraries(uev_node_sweep PRIVATE nosp_core nosp_warnings)
set_target_properties(uev_node_sweep PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

if(NOSP_BUILD_TESTS)
    # The tool is tested from pytest against the labeler's own files: there is no C++ library to link.
    set(_uev_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    if(EXISTS "${_uev_python}")
        add_test(NAME uev_flow_py COMMAND "${_uev_python}" -m pytest -q -p no:cacheprovider "${CMAKE_CURRENT_SOURCE_DIR}/../tests")
        set_tests_properties(uev_flow_py PROPERTIES LABELS uev TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
