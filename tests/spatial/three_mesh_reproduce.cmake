# split-family-registry-three-mesh-parity-unevidenced (owner decision 2026-10-16:
# re-scope to "collected datasets reproduce"): on the bunny AND both contrasting
# meshes, collect a small dataset (its axis cost vector and view-depth vector are
# families 0 / 1 of the registry) and require nosp_dataset_verify to re-evaluate
# every record byte for byte (exit 0, no MISMATCH).
#
#   cmake -DDATAGEN=... -DVERIFY=... -DOUT=<dir> -DREPO=<repo root> -P three_mesh_reproduce.cmake
foreach(var DATAGEN VERIFY OUT REPO)
    if(NOT DEFINED ${var})
        message(FATAL_ERROR "three_mesh_reproduce.cmake needs -D${var}")
    endif()
endforeach()
file(MAKE_DIRECTORY "${OUT}")
set(meshes
    "bunny|${REPO}/external/3d/bunny.obj.txt"
    "elongated_diagonal|${REPO}/assets/models/elongated_diagonal.obj.txt"
    "high_depth_complexity|${REPO}/assets/models/high_depth_complexity.obj.txt")
foreach(entry IN LISTS meshes)
    string(REPLACE "|" ";" parts "${entry}")
    list(GET parts 0 name)
    list(GET parts 1 mesh)
    if(NOT EXISTS "${mesh}")
        message(FATAL_ERROR "mesh missing: ${mesh}")
    endif()
    set(ds "${OUT}/${name}.nospds")
    file(REMOVE "${ds}" "${ds}.ckpt" "${ds}.provenance.json")
    execute_process(COMMAND "${DATAGEN}" --out "${ds}" --mesh "${mesh}" --views 6 --rays 16
                    RESULT_VARIABLE rc OUTPUT_QUIET ERROR_VARIABLE err)
    if(NOT rc EQUAL 0)
        message(FATAL_ERROR "${name}: nosp_datagen exited ${rc}: ${err}")
    endif()
    execute_process(COMMAND "${VERIFY}" --dataset "${ds}" --mesh "${mesh}"
                    RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err)
    if(NOT rc EQUAL 0 OR out MATCHES "MISMATCH record")
        message(FATAL_ERROR "${name}: nosp_dataset_verify exited ${rc}:\n${out}${err}")
    endif()
    string(REGEX MATCH "[0-9]+ records, [0-9]+ MATCH, 0 MISMATCH" summary "${out}")
    message(STATUS "${name}: ${summary}")
endforeach()
