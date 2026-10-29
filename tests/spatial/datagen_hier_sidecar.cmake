# hierarchical-collector-integration (--hier): PATH.hier is an opt-in sidecar.
#   1. Opt-in isolation: the .nospds bytes are identical with and without --hier,
#      and a run without --hier writes no hierarchical file.
#   2. PATH.hier holds one tree per view: its NOSPHIE viewCount equals the flat
#      record count (provenance `record_count`) and it has at least one node per view.
#   3. Determinism contract: --threads 1 and --threads 4 give byte-identical
#      .nospds and .hier files, and no journal is left behind.
#   4. Resume over a complete --hier run keeps .nospds and .hier byte-identical.
#   5. Refusals: --hier-max-depth without --hier or outside [1,3] is a usage error
#      (exit 3); a resume with a different depth, or a non-hier resume while
#      PATH.hier.ckpt exists, is refused (exit 2). Refused runs change no bytes.
#   6. The --seed usage line states the truth (provenance only).
# The interrupt-then-resume and crash-between-sidecars states need an in-process
# interruption, so they are covered by the nosp_collector_tests hier group
# (tests/spatial/test_batch_data_collector.cpp), not by this script.
#
#   cmake -DDATAGEN=<nosp_datagen> -DOUT=<dir> -P datagen_hier_sidecar.cmake
foreach(var DATAGEN OUT)
    if(NOT DEFINED ${var})
        message(FATAL_ERROR "datagen_hier_sidecar.cmake needs -D${var}")
    endif()
endforeach()
file(REMOVE_RECURSE "${OUT}")
file(MAKE_DIRECTORY "${OUT}")

function(run_datagen expect_rc)
    execute_process(COMMAND "${DATAGEN}" ${ARGN}
                    RESULT_VARIABLE rc OUTPUT_QUIET ERROR_VARIABLE err)
    if(NOT rc EQUAL expect_rc)
        message(FATAL_ERROR "nosp_datagen ${ARGN}: exit ${rc}, expected ${expect_rc}:\n${err}")
    endif()
endfunction()

function(sha_of path out)
    file(SHA256 "${path}" h)
    set(${out} "${h}" PARENT_SCOPE)
endfunction()

# Little-endian u32 at byte offset `offset` of `path`.
function(read_le32 path offset out)
    file(READ "${path}" hex OFFSET ${offset} LIMIT 4 HEX)
    string(SUBSTRING "${hex}" 0 2 b0)
    string(SUBSTRING "${hex}" 2 2 b1)
    string(SUBSTRING "${hex}" 4 2 b2)
    string(SUBSTRING "${hex}" 6 2 b3)
    math(EXPR value "0x${b3}${b2}${b1}${b0}")
    set(${out} "${value}" PARENT_SCOPE)
endfunction()

set(common --views 6 --rays 16 --seed 4242 --checkpoint 2)
set(a "${OUT}/a.nospds")
set(b "${OUT}/b.nospds")
set(b4 "${OUT}/b4.nospds")

# 1. Flat run without --hier, then the same configuration with --hier.
run_datagen(0 --out "${a}" ${common} --threads 1)
sha_of("${a}" ha)
if(EXISTS "${a}.hier" OR EXISTS "${a}.hier.ckpt" OR EXISTS "${a}.hier.journal")
    message(FATAL_ERROR "a run without --hier wrote a hierarchical file")
endif()

run_datagen(0 --out "${b}" ${common} --hier --threads 1)
sha_of("${b}" hb)
if(NOT ha STREQUAL hb)
    message(FATAL_ERROR "--hier changed the .nospds bytes: ${ha} vs ${hb}")
endif()
if(NOT EXISTS "${b}.hier")
    message(FATAL_ERROR "--hier wrote no PATH.hier")
endif()
if(EXISTS "${b}.hier.journal")
    message(FATAL_ERROR "the hierarchical journal was not removed at finalize")
endif()
sha_of("${b}.hier" hhb)

# 2. One tree per view; counts agree with the flat record count.
file(READ "${b}.provenance.json" prov)
string(REGEX MATCH "\"record_count\"[^0-9]*([0-9]+)" _ "${prov}")
set(flatRecords "${CMAKE_MATCH_1}")
read_le32("${b}.hier" 12 hierViews)
read_le32("${b}.hier" 16 hierNodes)
if(NOT hierViews EQUAL flatRecords)
    message(FATAL_ERROR "PATH.hier viewCount ${hierViews} != flat record_count ${flatRecords}")
endif()
if(hierNodes LESS hierViews)
    message(FATAL_ERROR "PATH.hier has ${hierNodes} nodes for ${hierViews} views")
endif()

# 3. Thread-count invariance of both files.
run_datagen(0 --out "${b4}" ${common} --hier --threads 4)
sha_of("${b4}" hb4)
sha_of("${b4}.hier" hhb4)
if(NOT hb4 STREQUAL hb)
    message(FATAL_ERROR ".nospds differs between --threads 1 and 4")
endif()
if(NOT hhb4 STREQUAL hhb)
    message(FATAL_ERROR ".hier differs between --threads 1 and 4: ${hhb} vs ${hhb4}")
endif()

# 4. Resume over a complete run: nothing re-collected, both files unchanged.
run_datagen(0 --out "${b}" ${common} --hier --threads 1 --resume)
sha_of("${b}" hbr)
sha_of("${b}.hier" hhbr)
if(NOT hbr STREQUAL hb OR NOT hhbr STREQUAL hhb)
    message(FATAL_ERROR "resume over a complete --hier run changed a file")
endif()

# 5. Refusals (no bytes may change).
run_datagen(3 --out "${OUT}/r.nospds" ${common} --hier-max-depth 2)
run_datagen(3 --out "${OUT}/r.nospds" ${common} --hier --hier-max-depth 4)
run_datagen(2 --out "${b}" ${common} --hier --hier-max-depth 2 --resume)
run_datagen(2 --out "${b}" ${common} --resume)
sha_of("${b}" hbx)
sha_of("${b}.hier" hhbx)
if(NOT hbx STREQUAL hb OR NOT hhbx STREQUAL hhb)
    message(FATAL_ERROR "a refused run changed the dataset or PATH.hier")
endif()
if(EXISTS "${OUT}/r.nospds")
    message(FATAL_ERROR "a refused usage run wrote a dataset")
endif()

# 6. The --seed usage line.
execute_process(COMMAND "${DATAGEN}" --help RESULT_VARIABLE rc OUTPUT_QUIET ERROR_VARIABLE usage)
string(FIND "${usage}" "recorded in the provenance; the Fixed / Shells / LogUniform scatter is deterministic and does not use it" at)
if(at EQUAL -1)
    message(FATAL_ERROR "the --seed usage line does not state that the seed is provenance-only")
endif()

message(STATUS "datagen_hier_sidecar: .nospds identical with/without --hier (${hb}); .hier ${hhb} identical at threads 1/4 and after resume; ${hierViews} views, ${hierNodes} nodes; refusals OK")

# Audit fix (batch 37): a fresh run WITHOUT --hier over a hier dataset removes the
# stale PATH.hier* (they would describe another dataset), so a later
# --hier --resume cannot accept them.
run_datagen(0 --out "${b}" ${common} --threads 1)
foreach(stale "${b}.hier" "${b}.hier.ckpt" "${b}.hier.journal")
    if(EXISTS "${stale}")
        message(FATAL_ERROR "a fresh non-hier run left ${stale} behind")
    endif()
endforeach()
message(STATUS "datagen_hier_sidecar: a fresh non-hier run removes stale PATH.hier*")
