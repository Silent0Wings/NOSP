# knn-proto-runtime-replay-predictor: `nosp_runtime_replay --predictor knn-proto` argument
# and refusal contract (the success path and the stale-mesh exit 4 are covered in-process by
# knn_proto_replay, which can generate a .nospknn for its synthetic mesh):
#   missing file                     -> 2
#   garbage file (bad magic / size)  -> 2
#   --predictor knn-proto, no --prototypes                -> 3
#   --prototypes without --predictor knn-proto            -> 3
#   knn-proto combined with --model / --baseline-only / --records -> 3
#
#   cmake -DREPLAY=<nosp_runtime_replay> -DOUT=<dir> -P knn_proto_replay_cli.cmake
foreach(var REPLAY OUT)
    if(NOT DEFINED ${var})
        message(FATAL_ERROR "knn_proto_replay_cli.cmake needs -D${var}")
    endif()
endforeach()

file(REMOVE_RECURSE "${OUT}")
file(MAKE_DIRECTORY "${OUT}")

function(expect_exit code)
    execute_process(COMMAND ${ARGN} RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err)
    if(NOT rc EQUAL ${code})
        message(FATAL_ERROR "expected exit ${code}, got ${rc}: ${ARGN}\n${out}\n${err}")
    endif()
endfunction()

file(WRITE "${OUT}/garbage.nospknn" "this is not a prototype file, just text long enough to pass a size check ......................")

expect_exit(2 "${REPLAY}" --predictor knn-proto --prototypes "${OUT}/missing.nospknn" --frames 5 --out "${OUT}/r_missing")
expect_exit(2 "${REPLAY}" --predictor knn-proto --prototypes "${OUT}/garbage.nospknn" --frames 5 --out "${OUT}/r_garbage")
expect_exit(3 "${REPLAY}" --predictor knn-proto --frames 5 --out "${OUT}/r_noproto")
expect_exit(3 "${REPLAY}" --prototypes "${OUT}/garbage.nospknn" --baseline-only --frames 5 --out "${OUT}/r_stray")
expect_exit(3 "${REPLAY}" --predictor knn-proto --prototypes "${OUT}/garbage.nospknn" --baseline-only
            --frames 5 --out "${OUT}/r_combo1")
expect_exit(3 "${REPLAY}" --predictor knn-proto --prototypes "${OUT}/garbage.nospknn" --model m.onnx
            --frames 5 --out "${OUT}/r_combo2")
expect_exit(3 "${REPLAY}" --predictor knn-proto --prototypes "${OUT}/garbage.nospknn" --records r.bin
            --frames 5 --out "${OUT}/r_combo3")
message(STATUS "knn_proto_replay_cli: ok")
