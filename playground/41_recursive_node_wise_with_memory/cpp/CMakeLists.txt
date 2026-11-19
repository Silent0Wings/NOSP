# Playground idea 41: recursive node-wise with memory (namespace nosp::x41).
# Plan: .ignore/implementation/plan_recursive_node_wise_with_memory.md.
# Engine code (nosp_core) and ideas 38 and 39's libraries are linked, never copied or edited. No GLOB.
#
# Why C++ at all (the plan said Python only): scheduled sampling needs the labeler's answer on a
# node a predicted parent produced, and the measured residual needs rays traced on such a node.
# nosp_hier_datagen, x38_family_tree and x39_adaptive_tree all label greedy trees from the root,
# so none of them can do either. See the README.

add_library(x41_core STATIC src/NodeMemory.cpp)
target_include_directories(x41_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_link_libraries(x41_core PUBLIC x39_core x38_core nosp_core nosp_warnings)

# All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to build/tests,
# and the per-config property wins over the plain one.
add_executable(x41_memory_tree src/tools/x41_memory_tree.cpp)
target_link_libraries(x41_memory_tree PRIVATE x41_core)
set_target_properties(x41_memory_tree PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

if(NOSP_BUILD_TESTS)
    add_executable(nosp_x41_node_memory_tests tests/test_node_memory.cpp)
    target_link_libraries(nosp_x41_node_memory_tests PRIVATE x41_core)
    add_test(NAME x41_node_memory COMMAND nosp_x41_node_memory_tests
             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(x41_node_memory PROPERTIES LABELS x41)
    if(TARGET onnxruntime)   # x41_core links it through nosp_core: DLL beside the test + SKIP_RETURN_CODE 77
        nosp_register_onnx_test(x41_node_memory nosp_x41_node_memory_tests)
    endif()

    set(_x41_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    if(EXISTS "${_x41_python}")
        add_test(NAME x41_flow_py COMMAND "${_x41_python}" -m pytest -q -p no:cacheprovider "${CMAKE_CURRENT_SOURCE_DIR}/../tests")
        set_tests_properties(x41_flow_py PROPERTIES LABELS x41 TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
