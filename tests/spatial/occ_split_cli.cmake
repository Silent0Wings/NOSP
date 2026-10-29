# nosp_occ_split CLI smoke (idea 19 Phase I). Checks:
#   (a) `audit --smoke` exits 0 (PASS) or 4 (FAIL) and writes md + csv + json;
#   (b) `curve --smoke` exits 0 and writes occ_split_curve.csv;
#   (c) two runs of each give byte-identical CSVs;
#   (d) usage refusals exit 3 (no mode, unknown mode, unknown flag, bad
#       resolution, bad budget, datagen); an unreadable mesh exits 2.
#
#   cmake -DOCC=<nosp_occ_split> -DOUT=<dir> -P occ_split_cli.cmake
foreach(var OCC OUT)
    if(NOT DEFINED ${var})
        message(FATAL_ERROR "occ_split_cli.cmake needs -D${var}")
    endif()
endforeach()

file(REMOVE_RECURSE "${OUT}")
file(MAKE_DIRECTORY "${OUT}")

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

# (a) audit: 0 or 4 are both acceptable.
foreach(run a b)
    run_cmd(rc "${OCC}" audit --smoke --out-dir "${OUT}/audit_${run}")
    if(NOT (rc EQUAL 0 OR rc EQUAL 4))
        message(FATAL_ERROR "audit --smoke: expected exit 0 or 4, got ${rc}\n${LAST_OUT}")
    endif()
    foreach(f occ_split_audit.md occ_split_audit.csv occ_split_audit.json)
        if(NOT EXISTS "${OUT}/audit_${run}/${f}")
            message(FATAL_ERROR "audit --smoke did not write ${f}\n${LAST_OUT}")
        endif()
    endforeach()
endforeach()

# (b)
foreach(run a b)
    expect_exit(0 "${OCC}" curve --smoke --views 2 --out-dir "${OUT}/curve_${run}")
    if(NOT EXISTS "${OUT}/curve_${run}/occ_split_curve.csv")
        message(FATAL_ERROR "curve --smoke did not write occ_split_curve.csv")
    endif()
endforeach()

# (c)
foreach(pair audit_@occ_split_audit.csv curve_@occ_split_curve.csv audit_@occ_split_audit.json)
    string(REPLACE "@" ";" parts "${pair}")
    list(GET parts 0 d)
    list(GET parts 1 f)
    file(SHA256 "${OUT}/${d}a/${f}" ha)
    file(SHA256 "${OUT}/${d}b/${f}" hb)
    if(NOT ha STREQUAL hb)
        message(FATAL_ERROR "${f} differs between two identical runs")
    endif()
endforeach()
file(STRINGS "${OUT}/curve_a/occ_split_curve.csv" _curve_lines)
list(LENGTH _curve_lines _n)
if(_n LESS 65)
    message(FATAL_ERROR "curve CSV has only ${_n} lines (expected header + 64 stations per view)")
endif()

# (d)
expect_exit(3 "${OCC}")
expect_exit(3 "${OCC}" nonsense)
expect_exit(3 "${OCC}" audit --smoke --bogus 1 --out-dir "${OUT}/u1")
expect_exit(3 "${OCC}" audit --smoke --resolution 7 --out-dir "${OUT}/u2")
expect_exit(3 "${OCC}" audit --smoke --budget 2 --out-dir "${OUT}/u3")
expect_exit(3 "${OCC}" audit --smoke --views 0 --out-dir "${OUT}/u4")
expect_exit(3 "${OCC}" datagen --smoke --out-dir "${OUT}/u5")
expect_exit(2 "${OCC}" audit --smoke --mesh "${OUT}/no_such_mesh.obj" --out-dir "${OUT}/u6")
message(STATUS "occ_split_cli: ok (audit + curve smoke, deterministic, refusals)")
