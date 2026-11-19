# nosp_depth_budget_sweep CLI smoke (asymmetric-split-depth-experiment). Tiny run: 1 direction, 1 shell, 16x16 rays.
#   (a) default run: rows.csv + far_share.csv, NO rows_b.csv / REPORT.md (mode A only, as before mode B existed);
#   (b) two default runs give byte-identical far_share.csv;
#   (c) --mode both --report: rows_b.csv (52 data rows), REPORT.md with every section, pareto.csv, pregate verdict;
#   (d) --pregate-from / --pareto-from / --report-from post-processing write pregate.json / pareto.csv+md / REPORT.md;
#   (e) usage refusals exit 2 (bad --mode, no --out, unknown flag).
#
#   cmake -DSWEEP=<nosp_depth_budget_sweep> -DOUT=<dir> -P depth_budget_sweep_cli.cmake
foreach(var SWEEP OUT)
    if(NOT DEFINED ${var})
        message(FATAL_ERROR "depth_budget_sweep_cli.cmake needs -D${var}")
    endif()
endforeach()

file(REMOVE_RECURSE "${OUT}")
file(MAKE_DIRECTORY "${OUT}")

set(TINY --directions 1 --shells 1 --rays 16)

function(run_cmd var)
    execute_process(COMMAND ${ARGN} RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err)
    set(${var} ${rc} PARENT_SCOPE)
    set(LAST_OUT "${out}\n${err}" PARENT_SCOPE)
endfunction()

function(expect_exit code)
    run_cmd(rc ${ARGN})
    if(NOT rc EQUAL ${code})
        message(FATAL_ERROR "expected exit ${code}, got ${rc}: ${ARGN}\n${LAST_OUT}")
    endif()
endfunction()

function(expect_file path)
    if(NOT EXISTS "${path}")
        message(FATAL_ERROR "missing output ${path}")
    endif()
endfunction()

function(expect_contains path needle)
    file(READ "${path}" text)
    string(FIND "${text}" "${needle}" pos)
    if(pos EQUAL -1)
        message(FATAL_ERROR "${path} does not contain '${needle}'")
    endif()
endfunction()

# (a) default run
expect_exit(0 "${SWEEP}" --out "${OUT}/a" ${TINY})
expect_file("${OUT}/a/rows.csv")
expect_file("${OUT}/a/far_share.csv")
foreach(f rows_b.csv REPORT.md pareto.csv verdict.json)
    if(EXISTS "${OUT}/a/${f}")
        message(FATAL_ERROR "default run must not write ${f}")
    endif()
endforeach()
file(STRINGS "${OUT}/a/rows.csv" a_rows)
list(LENGTH a_rows a_n)
if(NOT a_n EQUAL 17)
    message(FATAL_ERROR "mode A rows.csv: expected header + 16 rows, got ${a_n} lines")
endif()

# (b) determinism of the far-share pass
expect_exit(0 "${SWEEP}" --out "${OUT}/a2" ${TINY})
file(READ "${OUT}/a/far_share.csv" fa)
file(READ "${OUT}/a2/far_share.csv" fb)
if(NOT fa STREQUAL fb)
    message(FATAL_ERROR "far_share.csv differs between two identical runs")
endif()

# (c) mode both + report
expect_exit(0 "${SWEEP}" --out "${OUT}/c" ${TINY} --mode both --report)
file(STRINGS "${OUT}/c/rows_b.csv" b_rows)
list(LENGTH b_rows b_n)
if(NOT b_n EQUAL 53)
    message(FATAL_ERROR "mode B rows_b.csv: expected header + 52 rows, got ${b_n} lines")
endif()
expect_file("${OUT}/c/REPORT.md")
expect_file("${OUT}/c/pareto.csv")
expect_file("${OUT}/c/pregate.json")
foreach(needle "# Depth budget sweep report" "Far-share pre-gate" "Mode A decision gate" "Pareto gate" "Not covered")
    expect_contains("${OUT}/c/REPORT.md" "${needle}")
endforeach()
foreach(needle "\"gatePassed\": false" "\"bestGainPct\": " "\"passingShells\": " "\"buildTimeIncreasePct\": ")
    expect_contains("${OUT}/c/verdict.json" "${needle}")
endforeach()

# (d) post-processing
expect_exit(0 "${SWEEP}" --out "${OUT}/d" --pregate-from "${OUT}/c/far_share.csv" --pareto-from "${OUT}/c/rows_b.csv")
expect_file("${OUT}/d/pregate.json")
expect_file("${OUT}/d/pareto.csv")
expect_file("${OUT}/d/pareto.md")
expect_contains("${OUT}/d/pregate.json" "\"verdict\"")
expect_exit(0 "${SWEEP}" --out "${OUT}/e" --report-from "${OUT}/c")
expect_file("${OUT}/e/REPORT.md")
expect_exit(1 "${SWEEP}" --out "${OUT}/f" --pregate-from "${OUT}/does_not_exist.csv")

# (e) usage refusals
expect_exit(2 "${SWEEP}" --out "${OUT}/g" --mode C)
expect_exit(2 "${SWEEP}" ${TINY})
expect_exit(2 "${SWEEP}" --out "${OUT}/g" --bogus)
message(STATUS "depth_budget_sweep_cli: PASS")
