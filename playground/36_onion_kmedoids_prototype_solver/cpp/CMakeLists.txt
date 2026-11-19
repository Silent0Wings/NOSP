# Playground idea 36: onion k-medoids prototype solver (namespace nosp::onionkm).
# Plan: .ignore/implementation/plan_onion_kmedoids_prototype_solver.md.
# A variant of idea 32. Engine code (nosp_core) is linked, never copied or edited.

add_library(onionkm_core STATIC src/OutcomeClusters.cpp)
target_include_directories(onionkm_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_link_libraries(onionkm_core PUBLIC nosp_core nosp_warnings)

# All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to build/tests,
# and the per-config property wins over the plain one.
add_executable(nosp_onion_kmedoids src/tools/nosp_onion_kmedoids.cpp)
target_link_libraries(nosp_onion_kmedoids PRIVATE onionkm_core)
set_target_properties(nosp_onion_kmedoids PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

if(NOSP_BUILD_TESTS)
    add_executable(nosp_onionkm_outcome_clusters_tests tests/test_outcome_clusters.cpp)
    target_link_libraries(nosp_onionkm_outcome_clusters_tests PRIVATE onionkm_core)
    add_test(NAME onionkm_outcome_clusters COMMAND nosp_onionkm_outcome_clusters_tests
             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(onionkm_outcome_clusters PROPERTIES LABELS onionkm)

    set(_onionkm_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    set(_onionkm_flow_test "${CMAKE_CURRENT_SOURCE_DIR}/../scripts/tests/test_onion_kmedoids_flow.py")
    if(EXISTS "${_onionkm_python}" AND EXISTS "${_onionkm_flow_test}")
        add_test(NAME onionkm_flow_py COMMAND "${_onionkm_python}" "${_onionkm_flow_test}")
        set_tests_properties(onionkm_flow_py PROPERTIES LABELS onionkm TIMEOUT 120
                             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
