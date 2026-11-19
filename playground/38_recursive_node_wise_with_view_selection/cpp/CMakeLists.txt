# Playground idea 38: recursive node-wise with view selection (namespace nosp::x38).
# Plan: .ignore/implementation/plan_recursive_node_wise_with_view_selection.md.
# Engine code (nosp_core) is linked, never copied or edited. No GLOB.
#
# Why C++ at all (the plan said Python only): HierarchicalLabeler always scores the axis
# family next to the listed ones, so `nosp_hier_datagen --families pca` labels mixed
# axis + pca trees, never a pca-only tree. And a recursive model's child features depend
# on the plane of its parent, which only ISplitFamily::PlaneFromParams can resolve.

add_library(x38_core STATIC src/FamilyLabeler.cpp src/TreeWalk.cpp)
target_include_directories(x38_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_link_libraries(x38_core PUBLIC nosp_core nosp_warnings)

# All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to build/tests,
# and the per-config property wins over the plain one.
add_executable(x38_family_tree src/tools/x38_family_tree.cpp)
target_link_libraries(x38_family_tree PRIVATE x38_core)
set_target_properties(x38_family_tree PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

if(NOSP_BUILD_TESTS)
    add_executable(nosp_x38_family_tree_tests tests/test_family_tree.cpp)
    target_link_libraries(nosp_x38_family_tree_tests PRIVATE x38_core)
    add_test(NAME x38_family_tree COMMAND nosp_x38_family_tree_tests
             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(x38_family_tree PROPERTIES LABELS x38)
    if(TARGET onnxruntime)   # x38_core links it through nosp_core: DLL beside the test + SKIP_RETURN_CODE 77
        nosp_register_onnx_test(x38_family_tree nosp_x38_family_tree_tests)
    endif()

    set(_x38_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    if(EXISTS "${_x38_python}")
        add_test(NAME x38_flow_py COMMAND "${_x38_python}" -m pytest -q -p no:cacheprovider "${CMAKE_CURRENT_SOURCE_DIR}/../tests")
        set_tests_properties(x38_flow_py PROPERTIES LABELS x38 TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
