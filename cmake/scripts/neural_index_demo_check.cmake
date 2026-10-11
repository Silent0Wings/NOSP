# =============================================================================
# CTest driver for nosp_neural_index_demo's bench mode
# (plan_neural_index_demo_frame_time_evidence.md; audit_20261007-222345 W2, W4;
# plan_gpu_timer_queries_demo.md).
#
#   cmake -DEXE=<demo> -DMODE=report -P neural_index_demo_check.cmake
#     Runs a short bench with --bench-gpu finish and requires exit 0 AND a
#     report with every phase row carrying a finite, positive mean -- an exit
#     code alone cannot catch a report that stopped printing or printed zeros.
#
#   cmake -DEXE=<demo> -DMODE=shot -DOUT_DIR=<dir> -P neural_index_demo_check.cmake
#     HTP row D: captures the same frame (index 40) once from a --smoke run and
#     once from a --bench-frames run and requires the two PNGs to be
#     byte-identical. Frame 40 lies inside the bench warm-up, so both runs reach
#     it through the same pose sequence; the FPS counter is not drawn on a shot
#     frame. A third capture runs with --bench-gpu timer: its batch flushes
#     before every timestamp marker change the submission order, and that frame
#     must still be byte-identical to the smoke frame.
#
#   cmake -DEXE=<demo> -DMODE=gpu -P neural_index_demo_check.cmake
#     HTP row U of plan_gpu_timer_queries_demo.md: --bench-gpu timer at 120
#     frames; exit 0, every GPU row present with a non-negative mean, GPU
#     Bunnies with a positive mean, and 0 stalled reads.
# =============================================================================
cmake_minimum_required(VERSION 3.20)

if(NOT EXE OR NOT MODE)
    message(FATAL_ERROR "neural_index_demo_check: EXE and MODE are required")
endif()

if(MODE STREQUAL "report")
    execute_process(
        COMMAND "${EXE}" --bench-frames 30 --instances 1000 --bench-gpu finish
        RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err)
    if(NOT rc EQUAL 0)
        message(FATAL_ERROR "bench run exited ${rc}\n${out}\n${err}")
    endif()
    if(NOT out MATCHES "--- BENCHMARK REPORT ---")
        message(FATAL_ERROR "no benchmark report in the output:\n${out}")
    endif()
    if(NOT out MATCHES "config: instances=1000 view-depth=off draw-cap=2000 bench-gpu=finish frames=30")
        message(FATAL_ERROR "report does not echo the configuration:\n${out}")
    endif()
    foreach(phase "Set View" "Index Query" "Oracle Query" "Compare" "Draw Submit"
                  "Forced Sync" "Present" "Total Frame")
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
elseif(MODE STREQUAL "gpu")
    execute_process(
        COMMAND "${EXE}" --bench-frames 120 --instances 1000 --bench-gpu timer
        RESULT_VARIABLE rc OUTPUT_VARIABLE out ERROR_VARIABLE err)
    if(NOT rc EQUAL 0)
        message(FATAL_ERROR "timer bench run exited ${rc}\n${out}\n${err}")
    endif()
    if(NOT out MATCHES "config: instances=1000 view-depth=off draw-cap=2000 bench-gpu=timer frames=120")
        message(FATAL_ERROR "report does not echo the timer configuration:\n${out}")
    endif()
    if(NOT out MATCHES "--- GPU TIMER REPORT")
        message(FATAL_ERROR "no GPU timer report in the output:\n${out}")
    endif()
    foreach(phase "GPU Clear" "GPU Grid" "GPU Bunnies" "GPU No-Cull" "GPU Sub-Vol" "GPU HUD"
                  "GPU Baseline" "GPU In-Frame" "GPU Period" "Poll CPU")
        # An unsigned decimal mean; a negative or missing value does not match.
        string(REGEX MATCH "${phase} +\\| +([0-9]+\\.[0-9]+) \\|" row "${out}")
        if(NOT row)
            message(FATAL_ERROR "GPU row '${phase}' missing or negative:\n${out}")
        endif()
    endforeach()
    string(REGEX MATCH "GPU Bunnies +\\| +([0-9]+\\.[0-9]+) \\|" row "${out}")
    if(CMAKE_MATCH_1 MATCHES "^0+\\.0+$")
        message(FATAL_ERROR "GPU Bunnies has a zero mean:\n${out}")
    endif()
    if(NOT out MATCHES "stalled reads 0 ")
        message(FATAL_ERROR "stalled reads are not 0:\n${out}")
    endif()
    message(STATUS "GPU timer report OK")
elseif(MODE STREQUAL "shot")
    if(NOT OUT_DIR)
        message(FATAL_ERROR "MODE=shot needs OUT_DIR")
    endif()
    file(MAKE_DIRECTORY "${OUT_DIR}")
    set(smoke_png "${OUT_DIR}/frame40_smoke.png")
    set(bench_png "${OUT_DIR}/frame40_bench.png")
    set(timer_png "${OUT_DIR}/frame40_timer.png")
    file(REMOVE "${smoke_png}" "${bench_png}" "${timer_png}")
    execute_process(
        COMMAND "${EXE}" --smoke 45 --shot-frame 40 --shot "${smoke_png}"
        RESULT_VARIABLE rc1 OUTPUT_VARIABLE out1 ERROR_VARIABLE err1)
    execute_process(
        COMMAND "${EXE}" --bench-frames 5 --shot-frame 40 --shot "${bench_png}"
        RESULT_VARIABLE rc2 OUTPUT_VARIABLE out2 ERROR_VARIABLE err2)
    execute_process(
        COMMAND "${EXE}" --bench-frames 5 --bench-gpu timer --shot-frame 40 --shot "${timer_png}"
        RESULT_VARIABLE rc3 OUTPUT_VARIABLE out3 ERROR_VARIABLE err3)
    if(NOT rc1 EQUAL 0 OR NOT rc2 EQUAL 0 OR NOT rc3 EQUAL 0)
        message(FATAL_ERROR "shot runs failed: smoke=${rc1} bench=${rc2} timer=${rc3}\n"
                            "${out1}${err1}\n${out2}${err2}\n${out3}${err3}")
    endif()
    if(NOT EXISTS "${smoke_png}" OR NOT EXISTS "${bench_png}" OR NOT EXISTS "${timer_png}")
        message(FATAL_ERROR "a shot was not written:\n${out1}${err1}\n${out2}${err2}\n${out3}${err3}")
    endif()
    execute_process(
        COMMAND "${CMAKE_COMMAND}" -E compare_files "${smoke_png}" "${bench_png}"
        RESULT_VARIABLE same)
    if(NOT same EQUAL 0)
        message(FATAL_ERROR "frame 40 differs between --smoke and --bench-frames: "
                            "${smoke_png} vs ${bench_png}")
    endif()
    execute_process(
        COMMAND "${CMAKE_COMMAND}" -E compare_files "${smoke_png}" "${timer_png}"
        RESULT_VARIABLE same_timer)
    if(NOT same_timer EQUAL 0)
        message(FATAL_ERROR "frame 40 differs between --smoke and --bench-gpu timer: "
                            "${smoke_png} vs ${timer_png}")
    endif()
    message(STATUS "frame 40 byte-identical with and without --bench-frames / --bench-gpu timer")
else()
    message(FATAL_ERROR "unknown MODE '${MODE}'")
endif()
