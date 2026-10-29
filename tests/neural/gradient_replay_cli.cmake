# partitioner-gradient: `nosp_runtime_replay --predictor gradient` end to end on the
# bunny. Checks:
#   (a) `nosp_partitioner_gradient --smoke --variant whole-view` writes records.bin;
#   (b) the replay on those records exits 0, prints one row per path, writes the
#       per-path gradient CSVs, and two runs give byte-identical CSVs;
#   (c) a missing records file exits 2; `--predictor gradient` without --records
#       and an unknown --predictor exit 3.
#
#   cmake -DGRADIENT=<nosp_partitioner_gradient> -DREPLAY=<nosp_runtime_replay>
#         -DOUT=<dir> -P gradient_replay_cli.cmake
foreach(var GRADIENT REPLAY OUT)
    if(NOT DEFINED ${var})
        message(FATAL_ERROR "gradient_replay_cli.cmake needs -D${var}")
    endif()
endforeach()

file(REMOVE_RECURSE "${OUT}")
file(MAKE_DIRECTORY "${OUT}")

function(expect_exit code)
    execute_process(COMMAND ${ARGN} RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err)
    if(NOT rc EQUAL ${code})
        message(FATAL_ERROR "expected exit ${code}, got ${rc}: ${ARGN}\n${out}\n${err}")
    endif()
    set(LAST_OUT "${out}" PARENT_SCOPE)
endfunction()

# (a)
expect_exit(0 "${GRADIENT}" --smoke --variant whole-view --out "${OUT}/col")
if(NOT EXISTS "${OUT}/col/records.bin")
    message(FATAL_ERROR "no records.bin under ${OUT}/col")
endif()

# (b)
foreach(run a b)
    expect_exit(0 "${REPLAY}" --predictor gradient --records "${OUT}/col/records.bin"
                --frames 30 --out "${OUT}/rep_${run}")
endforeach()
foreach(path static slow_orbit fast_orbit jitter revisit teleport)
    if(NOT LAST_OUT MATCHES "${path} +frames 30 +switches")
        message(FATAL_ERROR "no '${path}' row in the replay output:\n${LAST_OUT}")
    endif()
endforeach()
file(GLOB _csv_a "${OUT}/rep_a*_gradient.csv")
list(LENGTH _csv_a _n)
if(_n EQUAL 0)
    message(FATAL_ERROR "no *_gradient.csv written by the replay")
endif()
foreach(a IN LISTS _csv_a)
    string(REPLACE "rep_a" "rep_b" b "${a}")
    file(SHA256 "${a}" ha)
    file(SHA256 "${b}" hb)
    if(NOT ha STREQUAL hb)
        message(FATAL_ERROR "replay CSV differs between two runs: ${a} vs ${b}")
    endif()
endforeach()

# (c)
expect_exit(2 "${REPLAY}" --predictor gradient --records "${OUT}/missing.bin" --frames 5 --out "${OUT}/rep_missing")
expect_exit(3 "${REPLAY}" --predictor gradient --frames 5 --out "${OUT}/rep_norecords")
expect_exit(3 "${REPLAY}" --predictor nonsense --frames 5 --out "${OUT}/rep_unknown")
message(STATUS "gradient_replay_cli: ok (${_n} gradient CSVs, deterministic)")
