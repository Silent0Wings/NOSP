# ctest driver for the same-answers check of feature 75 (root split over the BVH). The feature prints its check at Load
# and does not fail on a difference, so this script reads the numbers back: on every held-out view the pick, the
# rejected flags and the counted costs must agree with the winner's recorded values, i.e. every count equals the view
# count and no rejected flag differs.
# Usage: cmake -DNOSP_APP=<path to nosp_app> -P check_75_same_answers.cmake
execute_process(
    COMMAND "${NOSP_APP}" --winners S10 --feature 75 --smoke 5
    OUTPUT_VARIABLE _out
    ERROR_VARIABLE _err
    RESULT_VARIABLE _rc)
message("${_out}${_err}")
if(NOT _rc EQUAL 0)
    message(FATAL_ERROR "nosp_app exited with ${_rc}")
endif()
string(REGEX MATCH
    "75 same answers on ([0-9]+) held-out views: pick ([0-9]+), rejected flag differs ([0-9]+), picked counted cost ([0-9]+), default SAH counted cost ([0-9]+)"
    _line "${_out}")
if(NOT _line)
    message(FATAL_ERROR "no feature 75 same-answers line in the output")
endif()
set(_n ${CMAKE_MATCH_1})
set(_pick ${CMAKE_MATCH_2})
set(_rejected ${CMAKE_MATCH_3})
set(_cost ${CMAKE_MATCH_4})
set(_sah ${CMAKE_MATCH_5})
if(_n LESS 1)
    message(FATAL_ERROR "feature 75 checked no views")
endif()
if(NOT _pick EQUAL _n OR NOT _cost EQUAL _n OR NOT _sah EQUAL _n OR NOT _rejected EQUAL 0)
    message(FATAL_ERROR "feature 75 differs from the winner: pick ${_pick}, rejected flag differs ${_rejected}, "
        "picked counted cost ${_cost}, default SAH counted cost ${_sah} (of ${_n} views)")
endif()
message("feature 75 same answers: ${_n} of ${_n} views")
