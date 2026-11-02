# Playground idea 35: k-means bucket gate (namespace nosp::kbg).
# Plan: .ignore/implementation/plan_kmeans_bucket_gate.md, Stage 1 Item 1.
# Links dsb_core (idea 34) and calls it; nothing in idea 34 is edited. No GLOB.

set(KBG_CORE_SOURCES
    src/GateFeatures.cpp
    src/KMeans.cpp
    src/ClusterLabels.cpp
    src/GateCalibration.cpp
    src/KbgFile.cpp
    src/BucketGate.cpp
    src/KbgBucketRuntime.cpp)

# GatedSceneStart.cpp includes OnnxRuntimeBridge.hpp; compile it only with ONNX present.
if(TARGET onnxruntime)
    list(APPEND KBG_CORE_SOURCES src/GatedSceneStart.cpp)
else()
    message(STATUS "kbg: onnxruntime target absent; GatedSceneStart.cpp and kbg_bench skipped")
endif()

add_library(kbg_core STATIC ${KBG_CORE_SOURCES})
target_include_directories(kbg_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_link_libraries(kbg_core PUBLIC dsb_core)

# ---- tools -> ${CMAKE_BINARY_DIR}/bin ---------------------------------------
function(kbg_add_tool tool_name src_rel)
    add_executable(${tool_name} "${src_rel}")
    target_link_libraries(${tool_name} PRIVATE kbg_core)
    # All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to
    # build/tests, and the per-config property wins over the plain one.
    set_target_properties(${tool_name} PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
endfunction()

kbg_add_tool(kbg_fit src/tools/kbg_fit.cpp)
if(TARGET onnxruntime)
    kbg_add_tool(kbg_bench src/tools/kbg_bench.cpp)
endif()

# ---- tests ------------------------------------------------------------------
# kbg_add_test(<name>): tests/test_<name>.cpp -> nosp_kbg_<short>_tests, CTest "kbg_<short>".
# A leading "kbg_" on <name> is not doubled (test_kbg_file.cpp -> kbg_file).
function(kbg_add_test name)
    string(REGEX REPLACE "^kbg_" "" _short "${name}")
    set(_target "nosp_kbg_${_short}_tests")
    add_executable(${_target} "tests/test_${name}.cpp" "${CMAKE_SOURCE_DIR}/tests/NoAllocTestHarness.cpp")
    target_include_directories(${_target} PRIVATE "${CMAKE_SOURCE_DIR}/tests")
    target_link_libraries(${_target} PRIVATE kbg_core)
    add_test(NAME kbg_${_short}
             COMMAND ${_target}
             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(kbg_${_short} PROPERTIES LABELS kbg)
    if(TARGET onnxruntime)   # kbg_core links it through dsb_core: DLL beside the test + SKIP_RETURN_CODE 77
        nosp_register_onnx_test(kbg_${_short} ${_target})
    endif()
endfunction()

kbg_add_test(gate_features)
kbg_add_test(kmeans)
kbg_add_test(cluster_labels)
kbg_add_test(gate_calibration)
kbg_add_test(kbg_file)
kbg_add_test(bucket_gate)
kbg_add_test(kbg_bucket_runtime)
if(TARGET onnxruntime)
    # The fixture is idea 34's tiny Model D; exit 77 skips when it is absent.
    kbg_add_test(gated_scene_start)
endif()
