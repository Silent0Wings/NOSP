# Playground idea 47: hybrid global local split (namespace nosp::spatial::hgl).
# Plan: .ignore/implementation/plan_hybrid_global_local_split.md.
# Engine code (nosp_core) is linked, never copied or edited. No GLOB.
#
# Why C++: nosp_hier_datagen has no forced-root flag, so labels below a fixed root need this
# small tool. It calls HierarchicalLabeler on each root child and edits nothing.

add_library(hgl_core STATIC src/hgl_label_below_root.cpp)
target_include_directories(hgl_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_link_libraries(hgl_core PUBLIC nosp_core nosp_warnings)

# All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to build/tests,
# and the per-config property wins over the plain one.
add_executable(hgl_label_below_root src/tools/hgl_label_below_root_main.cpp)
target_link_libraries(hgl_label_below_root PRIVATE hgl_core)
set_target_properties(hgl_label_below_root PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

if(NOSP_BUILD_TESTS)
    add_executable(nosp_hgl_label_below_root_tests tests/test_hgl_label_below_root.cpp)
    target_link_libraries(nosp_hgl_label_below_root_tests PRIVATE hgl_core x38_core)
    add_test(NAME hgl_label_below_root COMMAND nosp_hgl_label_below_root_tests
             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(hgl_label_below_root PROPERTIES LABELS hgl)
    if(TARGET onnxruntime)   # hgl_core links it through nosp_core: DLL beside the test + SKIP_RETURN_CODE 77
        nosp_register_onnx_test(hgl_label_below_root nosp_hgl_label_below_root_tests)
    endif()

    set(_hgl_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    if(EXISTS "${_hgl_python}")
        add_test(NAME hgl_flow_py COMMAND "${_hgl_python}" -m pytest -q -p no:cacheprovider "${CMAKE_CURRENT_SOURCE_DIR}/../tests")
        set_tests_properties(hgl_flow_py PROPERTIES LABELS hgl TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
