# Playground idea 52: frustum cell node-wise (namespace nosp::spatial::fcn).
# Plan: .ignore/implementation/plan_frustum_cell_node_wise.md.
# Engine code (nosp_core) and idea 39's x39_core are linked, never copied or edited. No GLOB.

add_library(fcn_core STATIC src/CellDepth.cpp)
target_include_directories(fcn_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_link_libraries(fcn_core PUBLIC x39_core nosp_core nosp_warnings)

# All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to build/tests,
# and the per-config property wins over the plain one.
add_executable(fcn_cell_depth_sweep src/fcn_cell_depth_sweep.cpp)
target_link_libraries(fcn_cell_depth_sweep PRIVATE fcn_core)
set_target_properties(fcn_cell_depth_sweep PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

if(NOSP_BUILD_TESTS)
    add_executable(nosp_fcn_cell_depth_tests tests/test_fcn_cell_depth_sweep.cpp)
    target_link_libraries(nosp_fcn_cell_depth_tests PRIVATE fcn_core)
    add_test(NAME fcn_cell_depth COMMAND nosp_fcn_cell_depth_tests
             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(fcn_cell_depth PROPERTIES LABELS fcn)
    if(TARGET onnxruntime)   # fcn_core links it through nosp_core: DLL beside the test + SKIP_RETURN_CODE 77
        nosp_register_onnx_test(fcn_cell_depth nosp_fcn_cell_depth_tests)
    endif()

    set(_fcn_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    if(EXISTS "${_fcn_python}")
        add_test(NAME fcn_flow_py COMMAND "${_fcn_python}" -m pytest -q -p no:cacheprovider "${CMAKE_CURRENT_SOURCE_DIR}/../tests")
        set_tests_properties(fcn_flow_py PROPERTIES LABELS fcn TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
