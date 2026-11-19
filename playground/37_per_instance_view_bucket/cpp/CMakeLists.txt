# Playground idea 37: per-instance view bucket (namespace nosp::pivb).
# Plan: .ignore/implementation/plan_per_instance_view_bucket.md, Stage 1 Item 1.
# Links dsb_core (idea 34) and calls it; nothing in idea 34 is edited. No GLOB.

set(PIVB_CORE_SOURCES
    src/InstanceRef.cpp
    src/VariantSelector.cpp
    src/ViewWorkload.cpp
    src/ViewTable.cpp
    src/BucketBuilder.cpp
    src/TwoLevelTrace.cpp
    src/PivbScene.cpp)

add_library(pivb_core STATIC ${PIVB_CORE_SOURCES})
target_include_directories(pivb_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_link_libraries(pivb_core PUBLIC dsb_core)

# ---- tools -> ${CMAKE_BINARY_DIR}/bin ---------------------------------------
function(pivb_add_tool tool_name src_rel)
    add_executable(${tool_name} "${src_rel}")
    target_link_libraries(${tool_name} PRIVATE pivb_core)
    # All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to
    # build/tests, and the per-config property wins over the plain one.
    set_target_properties(${tool_name} PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
endfunction()

pivb_add_tool(pivb_build src/tools/pivb_build.cpp)
pivb_add_tool(pivb_bench src/tools/pivb_bench.cpp)

# ---- tests ------------------------------------------------------------------
# pivb_add_test(<name>): tests/test_<name>.cpp -> nosp_pivb_<name>_tests, CTest "pivb_<name>".
function(pivb_add_test name)
    set(_target "nosp_pivb_${name}_tests")
    add_executable(${_target} "tests/test_${name}.cpp" "${CMAKE_SOURCE_DIR}/tests/NoAllocTestHarness.cpp")
    target_include_directories(${_target} PRIVATE "${CMAKE_SOURCE_DIR}/tests")
    target_link_libraries(${_target} PRIVATE pivb_core)
    add_test(NAME pivb_${name}
             COMMAND ${_target}
             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(pivb_${name} PROPERTIES LABELS pivb)
    if(TARGET onnxruntime)   # pivb_core links it through dsb_core: DLL beside the test + SKIP_RETURN_CODE 77
        nosp_register_onnx_test(pivb_${name} ${_target})
    endif()
endfunction()

pivb_add_test(view_axes)
pivb_add_test(instance_ref)
pivb_add_test(variant_selector)
pivb_add_test(bucket_builder)
pivb_add_test(view_table)
pivb_add_test(two_level_trace)
pivb_add_test(two_level_cull)
