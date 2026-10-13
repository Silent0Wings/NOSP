# datagen-smoke-deletes-user-output: `nosp_datagen --smoke` deletes its output
# on exit, so it must refuse any output path that already exists (and
# --resume), and must leave nothing behind on a clean run.
#
# Usage: cmake -DDATAGEN=<exe> -DWORK=<scratch dir> -P datagen_smoke_guard.cmake
# Run with the repository root as working directory (the bunny resolves there).

if(NOT DATAGEN OR NOT WORK)
    message(FATAL_ERROR "DATAGEN and WORK must be set")
endif()

file(REMOVE_RECURSE "${WORK}")
file(MAKE_DIRECTORY "${WORK}")

# 1. A pre-existing file must survive and the run must be refused (exit 3).
set(precious "${WORK}/precious.nospds")
file(WRITE "${precious}" "sentinel")
execute_process(COMMAND "${DATAGEN}" --smoke --views 2 --out "${precious}"
                RESULT_VARIABLE rc OUTPUT_QUIET ERROR_QUIET)
if(NOT rc EQUAL 3)
    message(FATAL_ERROR "existing --out: expected exit 3, got ${rc}")
endif()
if(NOT EXISTS "${precious}")
    message(FATAL_ERROR "existing --out was deleted by --smoke")
endif()
file(READ "${precious}" content)
if(NOT content STREQUAL "sentinel")
    message(FATAL_ERROR "existing --out was modified by --smoke")
endif()

# 2. A pre-existing checkpoint sidecar alone also refuses the run.
set(ckptOnly "${WORK}/ckpt_only.nospds")
file(WRITE "${ckptOnly}.ckpt" "sentinel")
execute_process(COMMAND "${DATAGEN}" --smoke --views 2 --out "${ckptOnly}"
                RESULT_VARIABLE rc OUTPUT_QUIET ERROR_QUIET)
if(NOT rc EQUAL 3 OR NOT EXISTS "${ckptOnly}.ckpt")
    message(FATAL_ERROR "existing .ckpt: expected exit 3 and the sidecar kept, got ${rc}")
endif()

# 3. --smoke --resume is refused outright.
execute_process(COMMAND "${DATAGEN}" --smoke --resume --views 2 --out "${WORK}/resume.nospds"
                RESULT_VARIABLE rc OUTPUT_QUIET ERROR_QUIET)
if(NOT rc EQUAL 3)
    message(FATAL_ERROR "--smoke --resume: expected exit 3, got ${rc}")
endif()

# 4. A fresh path runs and leaves no dataset, checkpoint or provenance behind.
set(fresh "${WORK}/fresh.nospds")
execute_process(COMMAND "${DATAGEN}" --smoke --views 2 --out "${fresh}"
                RESULT_VARIABLE rc OUTPUT_QUIET ERROR_QUIET)
if(NOT rc EQUAL 0)
    message(FATAL_ERROR "fresh --smoke run: expected exit 0, got ${rc}")
endif()
file(GLOB leftovers "${WORK}/fresh.nospds*")
if(leftovers)
    message(FATAL_ERROR "fresh --smoke run left files behind: ${leftovers}")
endif()

file(REMOVE_RECURSE "${WORK}")
message(STATUS "datagen_smoke_guard: 4/4 scenarios passed")
