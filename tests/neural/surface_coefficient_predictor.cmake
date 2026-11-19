# CTest driver for `surface_coefficient_predictor`
# (plan_svm_curved_occlusion_split.md Stage 3 Item 5).
#
#   1. Writes a deterministic random conditional field (K = 1, D = 64) with the
#      training venv (train_svm_surface.write_field) and exports it to ONNX with
#      export_svm_surface_onnx.py (which checks ONNX vs numpy parity itself).
#   2. Runs the C++ checks against that ONNX + field: ONNX theta == C++ closed
#      form (1e-5), batch N = 256 == 256 single calls, no allocation on N = 1.
# Missing venv or ONNX Runtime -> prints SKIP_77, which the test's
# SKIP_REGULAR_EXPRESSION turns into Skipped (a -P script cannot exit 77).

if(NOT EXISTS "${PY}")
    message(STATUS "SKIP_77 surface_coefficient_predictor: training venv missing (${PY})")
    return()
endif()
file(MAKE_DIRECTORY "${OUT}")
execute_process(
    COMMAND "${PY}" -c "import sys; sys.path.insert(0, r'${REPO}/tools/training'); import numpy as np; from train_svm_surface import FieldFile, sample_rff, write_field; D = 64; G, H, S, P = sample_rff(D, 0.15, 0.35, 0.5, 7); rng = np.random.default_rng(3); W = np.concatenate([[1.5, 0.05], rng.normal(0, 0.3, D)]).astype(np.float32)[None, :]; write_field(r'${OUT}/fixture.nospfield', FieldFile(D, 0.15, 0.35, 0.5, 7, 0.1, np.array([0.0, 0.1, 0.0]), 0.125, G, H, S, P, W))"
    RESULT_VARIABLE rc)
if(NOT rc EQUAL 0)
    message(FATAL_ERROR "fixture field generation failed (${rc})")
endif()
execute_process(
    COMMAND "${PY}" "${REPO}/tools/training/export_svm_surface_onnx.py" --field "${OUT}/fixture.nospfield"
            --out "${OUT}/fixture.onnx" --parity 1000
    RESULT_VARIABLE rc)
if(NOT rc EQUAL 0)
    message(FATAL_ERROR "ONNX export / parity failed (${rc})")
endif()
execute_process(COMMAND "${EXE}" "${OUT}/fixture.onnx" "${OUT}/fixture.nospfield" RESULT_VARIABLE rc)
if(rc EQUAL 77)
    message(STATUS "SKIP_77 surface_coefficient_predictor: built without ONNX Runtime")
    return()
endif()
if(NOT rc EQUAL 0)
    message(FATAL_ERROR "C++ predictor checks failed (${rc})")
endif()
