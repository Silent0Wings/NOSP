# hier-datagen-threading: `nosp_hier_datagen --threads N` must write a file
# byte-identical to `--threads 1` (views are independent; workers fill per-view
# slots and the file is written in view order).
#
#   cmake -DHIER=<nosp_hier_datagen> -DOUT=<dir> -P hier_datagen_threads.cmake
foreach(var HIER OUT)
    if(NOT DEFINED ${var})
        message(FATAL_ERROR "hier_datagen_threads.cmake needs -D${var}")
    endif()
endforeach()
file(MAKE_DIRECTORY "${OUT}")
foreach(n 1 4)
    execute_process(COMMAND "${HIER}" --out "${OUT}/t${n}.hier" --views 8 --rays 16 --seed 1337 --max-depth 3
                            --families axis,view_depth,pca --threads ${n}
                    RESULT_VARIABLE rc OUTPUT_QUIET ERROR_VARIABLE err)
    if(NOT rc EQUAL 0)
        message(FATAL_ERROR "--threads ${n}: nosp_hier_datagen exited ${rc}: ${err}")
    endif()
endforeach()
file(SHA256 "${OUT}/t1.hier" h1)
file(SHA256 "${OUT}/t4.hier" h4)
if(NOT h1 STREQUAL h4)
    message(FATAL_ERROR "--threads 4 output differs from --threads 1 (${h4} vs ${h1})")
endif()
message(STATUS "--threads 1 and 4: byte-identical (${h1})")
