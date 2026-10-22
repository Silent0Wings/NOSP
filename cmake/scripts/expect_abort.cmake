# expect_abort.cmake -- run a program that MUST abort, and pass only if it did so for
# the expected reason (death tests; CTest itself reports an abort as an exception).
#
#   cmake -DEXE=<program> -DEXPECT=<regex the abort message must match> -P expect_abort.cmake
#
# PASS: the program exits non-zero AND its stdout/stderr matches EXPECT.
# FAIL: it exits 0 (nothing aborted), or it aborts with any other message.
if(NOT EXE OR NOT EXPECT)
    message(FATAL_ERROR "usage: cmake -DEXE=<program> -DEXPECT=<regex> -P expect_abort.cmake")
endif()
execute_process(COMMAND "${EXE}" RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err)
set(all "${out}${err}")
if(rc STREQUAL "0")
    message(FATAL_ERROR "expected an abort, but ${EXE} exited 0:\n${all}")
endif()
if(NOT all MATCHES "${EXPECT}")
    message(FATAL_ERROR "${EXE} aborted (${rc}) but not with /${EXPECT}/:\n${all}")
endif()
message(STATUS "aborted as expected (${rc}): matched /${EXPECT}/")
