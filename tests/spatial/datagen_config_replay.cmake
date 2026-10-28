# run-config-and-determinism (Done when: "any dataset can be regenerated
# bit-identically from its manifest alone"): collect a small bunny dataset,
# then regenerate it from its PATH.config.json alone and require the two
# .nospds files to be byte-identical. Also checks the precedence contract
# (defaults < --config file < command line), the --key=value spelling, and
# the refusals (non-replay key in the file, malformed file).
#
#   cmake -DDATAGEN=... -DOUT=<dir> -P datagen_config_replay.cmake
foreach(var DATAGEN OUT)
    if(NOT DEFINED ${var})
        message(FATAL_ERROR "datagen_config_replay.cmake needs -D${var}")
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

# 1. Original run; --key=value spelling for two of its flags.
set(a "${OUT}/a.nospds")
run_datagen(0 --out "${a}" --views=6 --rays=16 --seed 4242 --threads 2)
if(NOT EXISTS "${a}.config.json")
    message(FATAL_ERROR "no config sidecar written: ${a}.config.json")
endif()
file(READ "${a}.config.json" cfg)
foreach(want "\"views\": \"6\"" "\"rays\": \"16\"" "\"seed\": \"4242\"" "\"_build_git_commit\"" "\"_compiler\"")
    string(FIND "${cfg}" "${want}" at)
    if(at EQUAL -1)
        message(FATAL_ERROR "config sidecar lacks ${want}:\n${cfg}")
    endif()
endforeach()
string(FIND "${cfg}" "\"out\"" at)
if(NOT at EQUAL -1)
    message(FATAL_ERROR "config sidecar must not record --out:\n${cfg}")
endif()

# 2. Replay from the sidecar alone (a different thread count must not matter).
set(b "${OUT}/b.nospds")
run_datagen(0 --config "${a}.config.json" --out "${b}" --threads 1)
file(SHA256 "${a}" ha)
file(SHA256 "${b}" hb)
if(NOT ha STREQUAL hb)
    message(FATAL_ERROR "replay is not byte-identical: ${ha} vs ${hb}")
endif()

# 3. Command line beats the file, wherever --config appears.
set(c "${OUT}/c.nospds")
run_datagen(0 --views 5 --config "${a}.config.json" --out "${c}")
file(SHA256 "${c}" hc)
if(hc STREQUAL ha)
    message(FATAL_ERROR "--views on the command line did not override the config file")
endif()
file(READ "${c}.config.json" cfgc)
string(FIND "${cfgc}" "\"views\": \"5\"" at)
if(at EQUAL -1)
    message(FATAL_ERROR "override not recorded in ${c}.config.json:\n${cfgc}")
endif()

# 4. Refusals are usage errors (exit 3) and create no dataset.
file(WRITE "${OUT}/bad_out.json" "{\"out\": \"x.nospds\"}")
run_datagen(3 --config "${OUT}/bad_out.json" --out "${OUT}/d.nospds")
file(WRITE "${OUT}/bad_json.json" "{views: 6")
run_datagen(3 --config "${OUT}/bad_json.json" --out "${OUT}/d.nospds")
if(EXISTS "${OUT}/d.nospds")
    message(FATAL_ERROR "a refused --config run wrote a dataset")
endif()
message(STATUS "datagen_config_replay: replay byte-identical (${ha}); precedence and refusals OK")
