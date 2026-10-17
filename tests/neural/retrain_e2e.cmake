# online-retraining-trigger Done-when (plan Stage 3 Item 3): an injected cost
# regression triggers retraining and recovery end to end.
#   1. train a healthy Model 1 on a small bunny dataset (train_model1.py);
#   2. inject the regression (inject_model1_regression.py: axis logits permuted);
#   3. nosp_retrain_e2e: healthy baseline -> injected (must trigger) -> shard via
#      nosp_datagen --poses -> real trainer -> hot reload -> recovered (exit 0).
#
#   cmake -DPY=... -DE2E=... -DDATAGEN=... -DREPO=... -DOUT=<dir> -P retrain_e2e.cmake
foreach(var PY E2E DATAGEN REPO OUT)
    if(NOT DEFINED ${var})
        message(FATAL_ERROR "retrain_e2e.cmake needs -D${var}")
    endif()
endforeach()
file(REMOVE_RECURSE "${OUT}")
file(MAKE_DIRECTORY "${OUT}")
set(base "${OUT}/base.nospds")
execute_process(COMMAND "${DATAGEN}" --out "${base}" --views 40 --rays 64 --seed 1337 --radius-scales 0.4,0.6,1,2,4,8
                RESULT_VARIABLE rc OUTPUT_QUIET ERROR_VARIABLE err)
if(NOT rc EQUAL 0)
    message(FATAL_ERROR "base dataset: nosp_datagen exited ${rc}: ${err}")
endif()
execute_process(COMMAND "${PY}" "${REPO}/tools/training/train_model1.py" --dataset "${base}" --epochs 20
                        --out-onnx "${OUT}/good.onnx"
                RESULT_VARIABLE rc OUTPUT_QUIET ERROR_VARIABLE err)
if(NOT rc EQUAL 0)
    message(FATAL_ERROR "train_model1.py (healthy) exited ${rc}: ${err}")
endif()
execute_process(COMMAND "${PY}" "${REPO}/tools/training/inject_model1_regression.py" "${OUT}/good.onnx" "${OUT}/bad.onnx"
                RESULT_VARIABLE rc OUTPUT_QUIET ERROR_VARIABLE err)
if(NOT rc EQUAL 0)
    message(FATAL_ERROR "inject_model1_regression.py exited ${rc}: ${err}")
endif()
execute_process(COMMAND "${E2E}" --good "${OUT}/good.onnx" --bad "${OUT}/bad.onnx" --datagen "${DATAGEN}"
                        --python "${PY}" --trainer "${REPO}/tools/training/train_model1.py" --work "${OUT}/work"
                        --report "${OUT}/report.md"
                RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_QUIET)
string(REGEX MATCHALL "(healthy|injected|recovered|held-out [a-z_]+):[^\n]*" lines "${out}")
foreach(l IN LISTS lines)
    message(STATUS "${l}")
endforeach()
if(NOT rc EQUAL 0)
    message(FATAL_ERROR "nosp_retrain_e2e exited ${rc} (0 = recovered)")
endif()
