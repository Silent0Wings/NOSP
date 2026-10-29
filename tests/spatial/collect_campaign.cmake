# collection-campaign-runner stage 1 (nosp_collect). Checks:
#   (a) --list exits 0 and names the three catalog meshes;
#   (b) --smoke exits 0 (bunny, 4 views, 16 rays, scratch directory removed);
#   (c) a one-mesh bunny campaign (--views 6 --rays 16) writes a bunny.nospds that is
#       BYTE-IDENTICAL to `nosp_datagen --poses <the campaign's pose CSV>` with the
#       same --views/--rays. The campaign collects from its own pose CSV, so the
#       comparison uses the same pose source (--poses), not the scatter path; the
#       --families list matches the campaign's expansion of `all`;
#   (d) an unknown mesh name exits 3; an unavailable category named explicitly exits
#       2 and names its owning entry; neither writes anything under the --out dir;
#   (e) a rerun on the same --out skips the mesh ("resume skip") and leaves the
#       dataset bytes unchanged;
#   (f) a missing provenance sidecar forces a recollect with the same bytes;
#   (g) winners + timing: <mesh>.winners.csv has the expected header and one row per
#       pose, its sha256 is recorded in campaign.json, a rerun reproduces its bytes;
#       --timing-repeats 3 writes <mesh>.timing.csv with one row per pose and leaves
#       bunny.nospds and bunny.winners.csv byte-identical; a rerun without the flag
#       removes the stale timing file; a negative --timing-repeats exits 3.
#
#   cmake -DCOLLECT=<nosp_collect> -DDATAGEN=<nosp_datagen> -DOUT=<dir> -DREPO=<repo root>
#         -P collect_campaign.cmake
foreach(var COLLECT DATAGEN OUT REPO)
    if(NOT DEFINED ${var})
        message(FATAL_ERROR "collect_campaign.cmake needs -D${var}")
    endif()
endforeach()

file(REMOVE_RECURSE "${OUT}")
file(MAKE_DIRECTORY "${OUT}")

# run_collect(<label> <expected exit code> <stdout var> <stderr var> <args...>)
function(run_collect label expected outvar errvar)
    execute_process(COMMAND "${COLLECT}" ${ARGN}
                    WORKING_DIRECTORY "${REPO}"
                    RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err)
    if(NOT rc STREQUAL "${expected}")
        message(FATAL_ERROR "${label}: nosp_collect exited ${rc}, expected ${expected}:\n${out}${err}")
    endif()
    set(${outvar} "${out}" PARENT_SCOPE)
    set(${errvar} "${err}" PARENT_SCOPE)
endfunction()

# (a) --list
run_collect("list" 0 list_out list_err --list)
foreach(name bunny elongated_diagonal high_depth_complexity)
    if(NOT list_out MATCHES "${name}")
        message(FATAL_ERROR "--list does not name mesh '${name}':\n${list_out}")
    endif()
endforeach()
message(STATUS "collect_campaign (a): --list names the three catalog meshes")

# (b) --smoke
run_collect("smoke" 0 smoke_out smoke_err --smoke)
if(NOT smoke_out MATCHES "smoke ok")
    message(FATAL_ERROR "--smoke did not report success:\n${smoke_out}${smoke_err}")
endif()
message(STATUS "collect_campaign (b): --smoke exit 0")

# (c) one-mesh bunny campaign == nosp_datagen --poses on the campaign's own pose CSV
set(camp "${OUT}/campaign")
run_collect("campaign bunny" 0 camp_out camp_err
            --out "${camp}" --meshes bunny --views 6 --rays 16)
foreach(f bunny.nospds bunny.poses.csv campaign.json)
    if(NOT EXISTS "${camp}/${f}")
        message(FATAL_ERROR "campaign did not write ${f} under ${camp}")
    endif()
endforeach()
if(NOT camp_out MATCHES "category 'structures' skipped")
    message(FATAL_ERROR "'all' did not report the skipped unavailable category:\n${camp_out}")
endif()

set(dg "${OUT}/datagen")
file(MAKE_DIRECTORY "${dg}")
execute_process(COMMAND "${DATAGEN}" --out "${dg}/bunny.nospds" --views 6 --rays 16
                        --poses "${camp}/bunny.poses.csv"
                        --families view_depth,camera_frame,free_oriented,pca
                WORKING_DIRECTORY "${REPO}"
                RESULT_VARIABLE dg_rc OUTPUT_VARIABLE dg_out ERROR_VARIABLE dg_err)
if(NOT dg_rc EQUAL 0)
    message(FATAL_ERROR "nosp_datagen --poses exited ${dg_rc}:\n${dg_out}${dg_err}")
endif()
file(SHA256 "${camp}/bunny.nospds" camp_sha)
file(SHA256 "${dg}/bunny.nospds" dg_sha)
if(NOT camp_sha STREQUAL dg_sha)
    message(FATAL_ERROR "campaign bunny.nospds (${camp_sha}) differs from nosp_datagen --poses (${dg_sha})")
endif()
message(STATUS "collect_campaign (c): bunny.nospds byte-identical to nosp_datagen --poses (${camp_sha})")

# (d) refusals: nothing may be written under the --out directory
run_collect("unknown mesh" 3 unk_out unk_err
            --out "${OUT}/refused" --meshes no_such_mesh)
run_collect("unavailable category" 2 un_out un_err
            --out "${OUT}/refused" --categories structures)
if(NOT un_err MATCHES "per-view-structure-selection")
    message(FATAL_ERROR "unavailable category did not name its owning entry:\n${un_err}")
endif()
if(EXISTS "${OUT}/refused")
    message(FATAL_ERROR "a refused campaign still created ${OUT}/refused")
endif()
message(STATUS "collect_campaign (d): unknown mesh -> 3, unavailable category -> 2 (owner named)")

# (e) rerun = resume: the mesh is skipped and its bytes do not change
run_collect("rerun" 0 rerun_out rerun_err
            --out "${camp}" --meshes bunny --views 6 --rays 16)
if(NOT rerun_out MATCHES "bunny: resume skip")
    message(FATAL_ERROR "rerun did not skip bunny:\n${rerun_out}")
endif()
file(SHA256 "${camp}/bunny.nospds" rerun_sha)
if(NOT rerun_sha STREQUAL camp_sha)
    message(FATAL_ERROR "rerun changed bunny.nospds")
endif()
message(STATUS "collect_campaign (e): rerun resume-skips bunny")

# (f) a missing sidecar is not a resumable mesh: delete the provenance, rerun,
# expect a recollect (no "resume skip") that restores it with the same bytes.
file(REMOVE "${camp}/bunny.nospds.provenance.json")
run_collect("sidecar" 0 side_out side_err
            --out "${camp}" --meshes bunny --views 6 --rays 16)
if(side_out MATCHES "bunny: resume skip")
    message(FATAL_ERROR "a mesh with a missing provenance sidecar was resume-skipped:\n${side_out}")
endif()
if(NOT EXISTS "${camp}/bunny.nospds.provenance.json")
    message(FATAL_ERROR "the recollect did not restore bunny.nospds.provenance.json")
endif()
file(SHA256 "${camp}/bunny.nospds" side_sha)
if(NOT side_sha STREQUAL camp_sha)
    message(FATAL_ERROR "the recollect changed bunny.nospds")
endif()
message(STATUS "collect_campaign (f): missing sidecar forces a recollect")

# (g) winners table and timing probe (stage 2). The camp directory is the bunny
# campaign of (c)-(f): 6 views, 16 rays, all categories, sidecar present.

# CSV rows without the '#' comment lines (the winners and timing files carry them).
function(csv_data_lines path outvar)
    file(STRINGS "${path}" lines)
    set(data)
    foreach(line IN LISTS lines)
        if(NOT line MATCHES "^#")
            list(APPEND data "${line}")
        endif()
    endforeach()
    set(${outvar} "${data}" PARENT_SCOPE)
endfunction()

set(expected_winners_header "pose_id,pos_x,pos_y,pos_z")
foreach(cat axis view_depth camera_frame free_oriented pca)
    string(APPEND expected_winners_header ",best_${cat}_cost,best_${cat}_index,best_${cat}_param0,best_${cat}_param1,best_${cat}_param2,best_${cat}_param3")
endforeach()
string(APPEND expected_winners_header ",overall_best_category,overall_best_cost,ties,sah_cost,gain_vs_sah_pct,best_structure,best_structure_cost")
set(expected_timing_header "pose_id,winner_category,winner_index,median_us,mad_us,min_us,repeats,warmup")

set(winners "${camp}/bunny.winners.csv")
if(NOT EXISTS "${winners}")
    message(FATAL_ERROR "campaign did not write bunny.winners.csv")
endif()
csv_data_lines("${winners}" win_rows)
list(LENGTH win_rows n_win)
if(NOT n_win EQUAL 7) # header + 6 poses
    message(FATAL_ERROR "bunny.winners.csv has ${n_win} data lines, expected a header and 6 pose rows")
endif()
list(GET win_rows 0 win_header)
if(NOT win_header STREQUAL expected_winners_header)
    message(FATAL_ERROR "bunny.winners.csv header differs:\n  got      ${win_header}\n  expected ${expected_winners_header}")
endif()
file(SHA256 "${winners}" winners_sha)
file(READ "${camp}/campaign.json" manifest_text)
string(FIND "${manifest_text}" "${winners_sha}" sha_pos)
if(sha_pos EQUAL -1)
    message(FATAL_ERROR "campaign.json does not record bunny.winners.csv sha256 ${winners_sha}")
endif()
message(STATUS "collect_campaign (g1): bunny.winners.csv has the expected header, 6 pose rows, sha256 in campaign.json")

# (g2) a rerun is a resume and reproduces the winners bytes
run_collect("winners rerun" 0 wr_out wr_err --out "${camp}" --meshes bunny --views 6 --rays 16)
if(NOT wr_out MATCHES "bunny: resume skip")
    message(FATAL_ERROR "winners rerun did not resume-skip bunny:\n${wr_out}")
endif()
file(SHA256 "${winners}" winners_sha2)
if(NOT winners_sha2 STREQUAL winners_sha)
    message(FATAL_ERROR "rerun changed bunny.winners.csv (${winners_sha} -> ${winners_sha2})")
endif()
message(STATUS "collect_campaign (g2): rerun reproduces bunny.winners.csv")

# (g3) timing: one row per pose; the labels and winners do not move
set(timing "${camp}/bunny.timing.csv")
run_collect("timing" 0 tm_out tm_err --out "${camp}" --meshes bunny --views 6 --rays 16 --timing-repeats 3)
if(NOT EXISTS "${timing}")
    message(FATAL_ERROR "--timing-repeats 3 did not write bunny.timing.csv")
endif()
csv_data_lines("${timing}" tm_rows)
list(LENGTH tm_rows n_tm)
if(NOT n_tm EQUAL 7)
    message(FATAL_ERROR "bunny.timing.csv has ${n_tm} data lines, expected a header and 6 pose rows")
endif()
list(GET tm_rows 0 tm_header)
if(NOT tm_header STREQUAL expected_timing_header)
    message(FATAL_ERROR "bunny.timing.csv header differs: ${tm_header}")
endif()
file(SHA256 "${camp}/bunny.nospds" tm_ds_sha)
if(NOT tm_ds_sha STREQUAL camp_sha)
    message(FATAL_ERROR "--timing-repeats changed bunny.nospds (${camp_sha} -> ${tm_ds_sha})")
endif()
file(SHA256 "${winners}" tm_win_sha)
if(NOT tm_win_sha STREQUAL winners_sha)
    message(FATAL_ERROR "--timing-repeats changed bunny.winners.csv")
endif()
file(READ "${camp}/campaign.json" manifest_timing)
string(FIND "${manifest_timing}" "bunny.timing.csv" timing_pos)
if(timing_pos EQUAL -1)
    message(FATAL_ERROR "campaign.json does not list bunny.timing.csv")
endif()
message(STATUS "collect_campaign (g3): --timing-repeats 3 writes 6 timing rows; bunny.nospds and bunny.winners.csv unchanged")

# (g4) without the flag the stale timing file is removed; the winners are unchanged
run_collect("plain rerun" 0 pr_out pr_err --out "${camp}" --meshes bunny --views 6 --rays 16)
if(EXISTS "${timing}")
    message(FATAL_ERROR "a run without --timing-repeats left the stale bunny.timing.csv")
endif()
file(SHA256 "${winners}" pr_win_sha)
if(NOT pr_win_sha STREQUAL winners_sha)
    message(FATAL_ERROR "plain rerun changed bunny.winners.csv")
endif()
message(STATUS "collect_campaign (g4): a run without timing removes the stale timing file")

# (g5) a negative repeat count is a usage error and writes nothing
run_collect("negative timing repeats" 3 neg_out neg_err
            --out "${OUT}/refused_timing" --meshes bunny --timing-repeats -1)
if(EXISTS "${OUT}/refused_timing")
    message(FATAL_ERROR "a refused --timing-repeats run still created its --out directory")
endif()
message(STATUS "collect_campaign (g5): --timing-repeats -1 -> exit 3, nothing written")
