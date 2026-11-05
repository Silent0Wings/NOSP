# Playground idea 39: recursive node-wise adaptive depth (namespace nosp::x39).
# Plan: .ignore/implementation/plan_recursive_node_wise_adaptive_depth.md.
# Engine code (nosp_core) and idea 38's x38_core are linked, never copied or edited. No GLOB.
#
# Why C++ at all (the plan said Python only): nosp_pred_eval tree mode and x38_family_tree
# both stop at heap nodes 0..6, a full depth-3 tree. A 7-split budget that may go to depth 4
# needs heap nodes 0..14, which the builder takes as they are. See the README.

add_library(x39_core STATIC src/DeepTree.cpp)
target_include_directories(x39_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_link_libraries(x39_core PUBLIC x38_core nosp_core nosp_warnings)

# All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to build/tests,
# and the per-config property wins over the plain one.
add_executable(x39_adaptive_tree src/tools/x39_adaptive_tree.cpp)
target_link_libraries(x39_adaptive_tree PRIVATE x39_core)
set_target_properties(x39_adaptive_tree PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

if(NOSP_BUILD_TESTS)
    add_executable(nosp_x39_deep_tree_tests tests/test_deep_tree.cpp)
    target_link_libraries(nosp_x39_deep_tree_tests PRIVATE x39_core)
    add_test(NAME x39_deep_tree COMMAND nosp_x39_deep_tree_tests
             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(x39_deep_tree PROPERTIES LABELS x39)
    if(TARGET onnxruntime)   # x39_core links it through nosp_core: DLL beside the test + SKIP_RETURN_CODE 77
        nosp_register_onnx_test(x39_deep_tree nosp_x39_deep_tree_tests)
    endif()

    set(_x39_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    if(EXISTS "${_x39_python}")
        add_test(NAME x39_flow_py COMMAND "${_x39_python}" -m pytest -q -p no:cacheprovider "${CMAKE_CURRENT_SOURCE_DIR}/../tests")
        set_tests_properties(x39_flow_py PROPERTIES LABELS x39 TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
