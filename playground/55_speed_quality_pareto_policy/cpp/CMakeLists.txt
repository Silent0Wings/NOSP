# Playground idea 55: speed quality pareto policy.
# Plan: .ignore/implementation/plan_speed_quality_pareto_policy.md.
# Engine code (nosp_core) is linked, never copied or edited. No GLOB.
#
# Why C++: nosp_structsel records no build time, and a counter is not a wall time. This small tool
# times what that tool builds and traces, through the same dispatch, and edits nothing there.

# All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to build/tests,
# and the per-config property wins over the plain one.
add_executable(spp_build_timer src/spp_build_timer.cpp)
target_link_libraries(spp_build_timer PRIVATE nosp_core nosp_warnings)
set_target_properties(spp_build_timer PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

if(NOSP_BUILD_TESTS)
    # The tool is tested from pytest against nosp_structsel's own files: there is no C++ library to link.
    set(_spp_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    if(EXISTS "${_spp_python}")
        add_test(NAME spp_flow_py COMMAND "${_spp_python}" -m pytest -q -p no:cacheprovider "${CMAKE_CURRENT_SOURCE_DIR}/../tests")
        set_tests_properties(spp_flow_py PROPERTIES LABELS spp TIMEOUT 600 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
