# =============================================================================
# CTest driver for nosp_neural_index_demo's bench mode
# (plan_neural_index_demo_frame_time_evidence.md; audit_20261007-222345 W2, W4).
#
#   cmake -DEXE=<demo> -DMODE=report -P neural_index_demo_check.cmake
#     Runs a short bench and requires exit 0 AND a report with every phase row
#     carrying a finite, positive mean -- an exit code alone cannot catch a
#     report that stopped printing or printed zeros.
#
#   cmake -DEXE=<demo> -DMODE=shot -DOUT_DIR=<dir> -P neural_index_demo_check.cmake
#     HTP row D: captures the same frame (index 40) once from a --smoke run and
#     once from a --bench-frames run and requires the two PNGs to be
#     byte-identical. Frame 40 lies inside the bench warm-up, so both runs reach
#     it through the same pose sequence; the FPS counter is not drawn on a shot
#     frame.
# =============================================================================
cmake_minimum_required(VERSION 3.20)

if(NOT EXE OR NOT MODE)
    message(FATAL_ERROR "neural_index_demo_check: EXE and MODE are required")
endif()

if(MODE STREQUAL "report")
    execute_process(
        COMMAND "${EXE}" --bench-frames 30 --instances 1000 --bench-gpu on
        RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err)
    if(NOT rc EQUAL 0)
        message(FATAL_ERROR "bench run exited ${rc}\n${out}\n${err}")
    endif()
    if(NOT out MATCHES "--- BENCHMARK REPORT ---")
        message(FATAL_ERROR "no benchmark report in the output:\n${out}")
    endif()
    if(NOT out MATCHES "config: instances=1000 view-depth=off draw-cap=2000 bench-gpu=on frames=30")
        message(FATAL_ERROR "report does not echo the configuration:\n${out}")
    endif()
    foreach(phase "Set View" "Index Query" "Oracle Query" "Compare" "Draw Submit"
                  "GPU Draw" "Present" "Total Frame")
        # "<phase> | <mean> | ..." -- the mean must be a positive decimal.
        string(REGEX MATCH "${phase} +\\| +([0-9]+\\.[0-9]+) \\|" row "${out}")
        if(NOT row)
            message(FATAL_ERROR "phase row '${phase}' missing:\n${out}")
        endif()
        set(mean "${CMAKE_MATCH_1}")
        if(mean MATCHES "^0+\\.0+$")
            message(FATAL_ERROR "phase '${phase}' has a zero mean (${mean}):\n${out}")
        endif()
    endforeach()
    message(STATUS "bench report OK")
elseif(MODE STREQUAL "shot")
    if(NOT OUT_DIR)
        message(FATAL_ERROR "MODE=shot needs OUT_DIR")
    endif()
    file(MAKE_DIRECTORY "${OUT_DIR}")
    set(smoke_png "${OUT_DIR}/frame40_smoke.png")
    set(bench_png "${OUT_DIR}/frame40_bench.png")
    file(REMOVE "${smoke_png}" "${bench_png}")
    execute_process(
        COMMAND "${EXE}" --smoke 45 --shot-frame 40 --shot "${smoke_png}"
        RESULT_VARIABLE rc1 OUTPUT_VARIABLE out1 ERROR_VARIABLE err1)
    execute_process(
        COMMAND "${EXE}" --bench-frames 5 --shot-frame 40 --shot "${bench_png}"
        RESULT_VARIABLE rc2 OUTPUT_VARIABLE out2 ERROR_VARIABLE err2)
    if(NOT rc1 EQUAL 0 OR NOT rc2 EQUAL 0)
        message(FATAL_ERROR "shot runs failed: smoke=${rc1} bench=${rc2}\n${out1}${err1}\n${out2}${err2}")
    endif()
    if(NOT EXISTS "${smoke_png}" OR NOT EXISTS "${bench_png}")
        message(FATAL_ERROR "a shot was not written:\n${out1}${err1}\n${out2}${err2}")
    endif()
    execute_process(
        COMMAND "${CMAKE_COMMAND}" -E compare_files "${smoke_png}" "${bench_png}"
        RESULT_VARIABLE same)
    if(NOT same EQUAL 0)
        message(FATAL_ERROR "frame 40 differs between --smoke and --bench-frames: "
                            "${smoke_png} vs ${bench_png}")
    endif()
    message(STATUS "frame 40 byte-identical with and without --bench-frames")
else()
    message(FATAL_ERROR "unknown MODE '${MODE}'")
endif()
