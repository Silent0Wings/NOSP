# Playground idea 34: directional scene buckets (namespace nosp::dsb).
# Plan: .ignore/implementation/plan_directional_scene_buckets.md, Stage 1 Item 1.
# No GLOB: every source is listed explicitly and guarded by EXISTS so the
# subproject configures while implementation files are still being written.

set(DSB_CORE_CANDIDATES
    src/DsbScene.cpp
    src/FaceWorkload.cpp
    src/DirectionalBuildParams.cpp
    src/DirectionalTreeBuilder.cpp
    src/SceneDescriptor.cpp
    src/DsbScorer.cpp
    src/DsbDatasetFile.cpp
    src/DsbBucketRuntime.cpp
    src/DsbSceneStart.cpp)

set(DSB_CORE_SOURCES "")
foreach(_src IN LISTS DSB_CORE_CANDIDATES)
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${_src}")
        list(APPEND DSB_CORE_SOURCES "${_src}")
    endif()
endforeach()

if(NOT DSB_CORE_SOURCES)
    message(STATUS "dsb: no sources exist yet; dsb_core not built")
    return()
endif()

# DsbSceneStart.cpp includes OnnxRuntimeBridge.hpp; compile it only with ONNX present.
if(NOT TARGET onnxruntime)
    list(FILTER DSB_CORE_SOURCES EXCLUDE REGEX "src/DsbSceneStart\\.cpp$")
    message(STATUS "dsb: onnxruntime target absent; DsbSceneStart.cpp and dsb_scene_start skipped")
endif()

add_library(dsb_core STATIC ${DSB_CORE_SOURCES})
target_include_directories(dsb_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")
target_link_libraries(dsb_core PUBLIC nosp_core nosp_warnings)
if(TARGET onnxruntime)
    target_link_libraries(dsb_core PUBLIC onnxruntime)
endif()

# ---- tools -> ${CMAKE_BINARY_DIR}/bin ---------------------------------------
function(dsb_add_tool tool_name src_rel)
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${src_rel}")
        add_executable(${tool_name} "${src_rel}")
        target_link_libraries(${tool_name} PRIVATE dsb_core)
        # All three: the root sets CMAKE_RUNTIME_OUTPUT_DIRECTORY_{DEBUG,RELEASE} to
        # build/tests, and the per-config property wins over the plain one.
        set_target_properties(${tool_name} PROPERTIES
            RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
            RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
            RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
    endif()
endfunction()

dsb_add_tool(dsb_collect src/tools/dsb_collect.cpp)
dsb_add_tool(dsb_bench   src/tools/dsb_bench.cpp)
if(TARGET dsb_bench AND TARGET onnxruntime)
    target_compile_definitions(dsb_bench PRIVATE DSB_HAVE_ONNX=1)   # E2 (RunSceneStart) needs the ONNX bridge
endif()
if(TARGET onnxruntime)
    dsb_add_tool(dsb_scene_start src/tools/dsb_scene_start.cpp)
endif()

# ---- tests ------------------------------------------------------------------
# dsb_add_test(<name>): tests/test_<name>.cpp -> nosp_dsb_<name>_tests, CTest "dsb_<name>".
# A leading "dsb_" on <name> is not doubled (test_dsb_scene.cpp -> dsb_scene).
function(dsb_add_test name)
    set(_file "${CMAKE_CURRENT_SOURCE_DIR}/tests/test_${name}.cpp")
    if(NOT EXISTS "${_file}")
        return()
    endif()
    string(REGEX REPLACE "^dsb_" "" _short "${name}")
    set(_target "nosp_dsb_${_short}_tests")
    add_executable(${_target} "${_file}" "${CMAKE_SOURCE_DIR}/tests/NoAllocTestHarness.cpp")
    target_include_directories(${_target} PRIVATE "${CMAKE_SOURCE_DIR}/tests")
    target_link_libraries(${_target} PRIVATE dsb_core)
    add_test(NAME dsb_${_short}
             COMMAND ${_target}
             WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(dsb_${_short} PROPERTIES LABELS dsb)
endfunction()

dsb_add_test(contracts)
dsb_add_test(dsb_scene)
dsb_add_test(face_workload)
dsb_add_test(directional_build_params)
dsb_add_test(directional_tree_builder)
dsb_add_test(scene_descriptor)
dsb_add_test(dsb_scorer)
dsb_add_test(dsb_dataset_file)
dsb_add_test(dsb_bucket_runtime)
dsb_add_test(dsb_collect)
if(TARGET onnxruntime)
    dsb_add_test(dsb_scene_start)
    # The end-to-end RunSceneStart check skips (exit 77) until a Model D ONNX
    # fixture exists (NOSP_DSB_MODEL); the pure decode / snap / fallback checks
    # still run and fail the test on their own.
    if(TEST dsb_dsb_scene_start)
        set_tests_properties(dsb_dsb_scene_start PROPERTIES SKIP_RETURN_CODE 77)
    elseif(TEST dsb_scene_start)
        set_tests_properties(dsb_scene_start PROPERTIES SKIP_RETURN_CODE 77)
    endif()
endif()

# Model D (scripts/model): reader, tie-set loss, determinism, ONNX contract + parity
# on synthetic .nospdsb data (needs the training venv).
set(_dsb_venv_python "${CMAKE_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
set(_dsb_model_tests "${CMAKE_CURRENT_SOURCE_DIR}/../scripts/model/tests")
if(NOSP_BUILD_TESTS AND EXISTS "${_dsb_venv_python}" AND EXISTS "${_dsb_model_tests}/test_dsb_model.py")
    add_test(NAME dsb_model_py COMMAND "${_dsb_venv_python}" -m pytest -q "${_dsb_model_tests}")
    set_tests_properties(dsb_model_py PROPERTIES LABELS dsb TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()
