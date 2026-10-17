# performance-acceptance-gate `measured-inputs`: nosp_benchmark --gate never
# passes on unmeasured or tampered inputs.
#   no --inputs                -> exit 3 (INCOMPLETE)
#   a required metric missing  -> exit 3 (INCOMPLETE)
#   a source whose sha256 lies -> exit 4 (refused)
#   valid measured inputs      -> exit 0 / 2 (a verdict), files written
#
#   cmake -DBENCH=<nosp_benchmark> -DOUT=<dir> -P gate_inputs.cmake
foreach(var BENCH OUT)
    if(NOT DEFINED ${var})
        message(FATAL_ERROR "gate_inputs.cmake needs -D${var}")
    endif()
endforeach()
file(REMOVE_RECURSE "${OUT}")
file(MAKE_DIRECTORY "${OUT}")
file(WRITE "${OUT}/src.txt" "measured source\n")
file(SHA256 "${OUT}/src.txt" sha)

function(run_gate inputs expect label)
    if(inputs STREQUAL "")
        execute_process(COMMAND "${BENCH}" --gate --gate-out "${OUT}/v" --benchmark_filter=none
                        RESULT_VARIABLE rc OUTPUT_QUIET ERROR_VARIABLE err)
    else()
        execute_process(COMMAND "${BENCH}" --gate --inputs "${inputs}" --gate-out "${OUT}/v" --benchmark_filter=none
                        RESULT_VARIABLE rc OUTPUT_QUIET ERROR_VARIABLE err)
    endif()
    if(NOT rc MATCHES "${expect}")
        message(FATAL_ERROR "${label}: exit ${rc}, expected ${expect}: ${err}")
    endif()
    message(STATUS "${label}: exit ${rc} (expected ${expect})")
endfunction()

set(m "{\"value\": 1, \"source\": \"${OUT}/src.txt\", \"sha256\": \"${sha}\"}")
set(bad "{\"value\": 1, \"source\": \"${OUT}/src.txt\", \"sha256\": \"0000\"}")
file(WRITE "${OUT}/missing.json" "{\"version\": 1, \"backend\": \"t\", \"metrics\": {\"inference_latency_p99_us\": ${m}}}")
file(WRITE "${OUT}/tampered.json" "{\"version\": 1, \"backend\": \"t\", \"metrics\": {\"inference_latency_p99_us\": ${m}, \"composite_reduction_pct\": ${m}, \"oracle_parity_pct\": ${bad}, \"steady_state_allocations\": ${m}}}")
file(WRITE "${OUT}/valid.json" "{\"version\": 1, \"backend\": \"t\", \"metrics\": {\"inference_latency_p99_us\": ${m}, \"composite_reduction_pct\": ${m}, \"oracle_parity_pct\": ${m}, \"steady_state_allocations\": ${m}}}")

run_gate("" "^3$" "no inputs")
run_gate("${OUT}/missing.json" "^3$" "missing metric")
run_gate("${OUT}/tampered.json" "^4$" "sha256 mismatch")
run_gate("${OUT}/valid.json" "^(0|2)$" "valid inputs")
if(NOT EXISTS "${OUT}/v/acceptance_verdict.md")
    message(FATAL_ERROR "valid inputs: no verdict written")
endif()
file(READ "${OUT}/v/acceptance_verdict.md" md)
if(NOT md MATCHES "## Measured inputs")
    message(FATAL_ERROR "valid inputs: verdict lacks the Measured inputs table")
endif()
