# =============================================================================
# NOSP example targets: one declaration per example.
# =============================================================================
# plan_examples_category_folders.md. A demo's category is declared exactly once,
# in the nosp_add_example() call that creates it. Everything else is derived from
# that one string:
#
#   * the executable's output folder   -> build/examples/<category-folder>/
#   * the CTest smoke entry            -> smoke_<target>  (--smoke 30)
#   * the CTest verify entry           -> verify_<target> (--verify)
#   * the ONNX Runtime DLL placement   -> copied beside every example
#   * the manifest row                 -> build/examples/examples_manifest.json
#
# and the manifest is what scripts/dashboard.html and scripts/dashboard_server.ps1
# read, so the dashboard cards, the filter buttons, their counts and the launcher
# all agree with the build by construction (the hand-maintained counts in the old
# HTML went stale: "All (13)" for 16 cards).
#
# -----------------------------------------------------------------------------
# PUBLIC INTERFACE (FROZEN -- other plans call into it; do not rename or change
# the meaning of a parameter without updating every caller)
# -----------------------------------------------------------------------------
#
#   nosp_example_category_folder(<category-label> <out-var>)
#       Resolve a dashboard category label to its folder name. An unknown label
#       is a configure-time FATAL_ERROR naming the known labels.
#
#   nosp_add_example(<target>
#       CATEGORY           <category-label>     # required, from the closed table
#       TITLE              "<title>"            # required, dashboard card title
#       SUMMARY            "<one line>"         # required, dashboard card body
#       KEYS               "<keyboard legend>"  # required, dashboard card footer
#       SOURCES            <source>...          # required
#       [ORDER             <n>]                 # dashboard ordering, default 5000
#       [EXAMPLE_ID        <id>]                # e.g. E04; legacy demos omit it
#       [MOVED_FROM        <category-label>]    # records a recategorization
#       [LIBS              <library>...]        # default: raylib (+ winmm on Windows)
#       [INCLUDE_DIRS      <dir>...]            # added to the default include set
#       [SYSTEM_INCLUDE_DIRS <dir>...]          # third-party headers, -isystem
#       [DEFINES           <define>...]
#       [NO_SMOKE]                              # do not register smoke_<target>
#       [VERIFY]                                # register verify_<target>
#   )
#
#   nosp_write_examples_manifest()
#       Write build/examples/examples_manifest.json, build/examples/README.txt
#       (the old flat path -> category path map) plus the category folders and
#       the ONNX Runtime DLL copies. Registered automatically via
#       cmake_language(DEFER), so it always runs after EVERY example -- including
#       the ones a cmake/examples/*.cmake fragment registers -- and never needs a
#       call site in CMakeLists.txt.
#
# The manifest is deterministic: rows are sorted by (ORDER, target), no timestamp
# or path-of-the-day is embedded, and reconfiguring twice yields byte-identical
# bytes. The lint test tests/lint/test_examples_manifest.py depends on that.
# =============================================================================

if(DEFINED NOSP_EXAMPLES_CMAKE_INCLUDED)
    return()
endif()
set(NOSP_EXAMPLES_CMAKE_INCLUDED TRUE)

# -----------------------------------------------------------------------------
# Category label -> folder under build/examples/. Closed table.
# -----------------------------------------------------------------------------
set(NOSP_EXAMPLE_CATEGORY_TABLE
    "Camera & Rig|camera_rig"
    "Spatial Indexing|spatial_indexing"
    "Render Engine|render_engine"
    "Neural Runtime|neural_runtime"
    "Benchmark|benchmark"
    "Data Collection|data_collection"
    "Training & Evaluation|training_evaluation"
)

set(NOSP_EXAMPLE_CATEGORY_LABELS "")
set(NOSP_EXAMPLE_CATEGORY_FOLDERS "")
foreach(_nosp_cat_row IN LISTS NOSP_EXAMPLE_CATEGORY_TABLE)
    string(REPLACE "|" ";" _nosp_cat_parts "${_nosp_cat_row}")
    list(GET _nosp_cat_parts 0 _nosp_cat_label)
    list(GET _nosp_cat_parts 1 _nosp_cat_folder)
    list(APPEND NOSP_EXAMPLE_CATEGORY_LABELS "${_nosp_cat_label}")
    list(APPEND NOSP_EXAMPLE_CATEGORY_FOLDERS "${_nosp_cat_folder}")
endforeach()

function(nosp_example_category_folder category out_var)
    foreach(_row IN LISTS NOSP_EXAMPLE_CATEGORY_TABLE)
        string(REPLACE "|" ";" _parts "${_row}")
        list(GET _parts 0 _label)
        if(_label STREQUAL "${category}")
            list(GET _parts 1 _folder)
            set(${out_var} "${_folder}" PARENT_SCOPE)
            return()
        endif()
    endforeach()
    string(REPLACE ";" "', '" _known "${NOSP_EXAMPLE_CATEGORY_LABELS}")
    message(FATAL_ERROR
        "NOSP nosp_add_example: unknown CATEGORY '${category}'. Known categories "
        "are '${_known}'. Add the new category to NOSP_EXAMPLE_CATEGORY_TABLE in "
        "cmake/NospExamples.cmake, or fix the typo: the output folder, the "
        "dashboard filter button and the manifest row all derive from this one "
        "string, so a misspelling here would put the example nowhere.")
endfunction()

# -----------------------------------------------------------------------------
# Internal helpers
# -----------------------------------------------------------------------------
# Zero-padded sort key so list(SORT) orders examples by pipeline position
# numerically rather than lexicographically ("10" must not sort before "9").
function(_nosp_order_key value out_var)
    if(NOT value MATCHES "^[0-9]+$")
        message(FATAL_ERROR
            "NOSP nosp_add_example: ORDER must be a non-negative integer, got "
            "'${value}'.")
    endif()
    set(_key "000000${value}")
    string(LENGTH "${_key}" _len)
    math(EXPR _start "${_len} - 6")
    string(SUBSTRING "${_key}" ${_start} 6 _key)
    set(${out_var} "${_key}" PARENT_SCOPE)
endfunction()

function(_nosp_json_escape value out_var)
    set(_s "${value}")
    string(REPLACE "\\" "\\\\" _s "${_s}")
    string(REPLACE "\"" "\\\"" _s "${_s}")
    string(REPLACE "\r" " " _s "${_s}")
    string(REPLACE "\n" " " _s "${_s}")
    string(REPLACE "\t" " " _s "${_s}")
    set(${out_var} "${_s}" PARENT_SCOPE)
endfunction()

# -----------------------------------------------------------------------------
# nosp_add_example: create one example executable and its manifest row.
# -----------------------------------------------------------------------------
function(nosp_add_example target)
    set(_options NO_SMOKE VERIFY)
    set(_one_value CATEGORY TITLE SUMMARY KEYS ORDER EXAMPLE_ID MOVED_FROM)
    # VERIFY_ARGS: extra argv for the verify_<target> CTest (e.g. --run-dir <bound run>).
    # VERIFY_FIXTURES: CTest fixtures the verify test requires (FIXTURES_REQUIRED).
    # SMOKE_ARGS / SMOKE_FIXTURES: the same for the smoke_<target> CTest (a demo that
    # needs real input files, e.g. --dataset / --predictions from a fixture).
    set(_multi_value SOURCES LIBS INCLUDE_DIRS SYSTEM_INCLUDE_DIRS DEFINES VERIFY_ARGS VERIFY_FIXTURES
                     SMOKE_ARGS SMOKE_FIXTURES)
    cmake_parse_arguments(ARG "${_options}" "${_one_value}" "${_multi_value}" ${ARGN})

    if(ARG_UNPARSED_ARGUMENTS)
        message(FATAL_ERROR
            "NOSP nosp_add_example(${target}): unrecognized argument(s): "
            "${ARG_UNPARSED_ARGUMENTS}. See the interface comment at the top of "
            "cmake/NospExamples.cmake.")
    endif()
    foreach(_required CATEGORY TITLE SUMMARY KEYS SOURCES)
        if(NOT ARG_${_required})
            message(FATAL_ERROR
                "NOSP nosp_add_example(${target}): ${_required} is required.")
        endif()
    endforeach()
    if(TARGET ${target})
        message(FATAL_ERROR
            "NOSP nosp_add_example(${target}): target already exists. An example "
            "declared twice would get two manifest rows and two smoke tests.")
    endif()

    nosp_example_category_folder("${ARG_CATEGORY}" _folder)

    add_executable(${target} ${ARG_SOURCES})

    set(_inc_dirs
        "${CMAKE_SOURCE_DIR}/include"
    )
    # Stage 1 SYSTEM audit (plan_strict_warning_flags_enforcement): the vendored
    # `external` tree and the ONNX Runtime distribution are third-party, so they
    # are consumed as SYSTEM includes and their diagnostics never enter the
    # first-party warning budget. Only the repository's own include/ stays a
    # normal include dir.
    set(_sys_inc_dirs
        "${CMAKE_SOURCE_DIR}/external"
    )
    if(EXISTS "${CMAKE_SOURCE_DIR}/external/onnxruntime/include")
        list(APPEND _sys_inc_dirs "${CMAKE_SOURCE_DIR}/external/onnxruntime/include")
    endif()
    list(APPEND _inc_dirs ${ARG_INCLUDE_DIRS})
    list(APPEND _sys_inc_dirs ${ARG_SYSTEM_INCLUDE_DIRS})
    target_include_directories(${target} PRIVATE ${_inc_dirs})
    if(_sys_inc_dirs)
        target_include_directories(${target} SYSTEM PRIVATE ${_sys_inc_dirs})
    endif()

    set(_libs ${ARG_LIBS})
    if(NOT _libs)
        set(_libs raylib)
        if(WIN32)
            list(APPEND _libs winmm)
        endif()
    endif()
    target_link_libraries(${target} PRIVATE ${_libs})

    # First-party warning flags (plan_strict_warning_flags_enforcement): every
    # example compiles under the shared nosp_warnings policy (/W4 /permissive-
    # or -Wall -Wextra, plus the NOSP_WARNINGS_AS_ERRORS gate). Attached inside
    # this helper so every caller -- including the cmake/examples/*.cmake
    # fragments -- inherits it for free; the parameter interface above stays
    # frozen. PRIVATE: the flags must never propagate to third-party targets.
    target_link_libraries(${target} PRIVATE nosp_warnings)

    if(ARG_DEFINES)
        target_compile_definitions(${target} PRIVATE ${ARG_DEFINES})
    endif()

    # The folder is the whole point: no executable may stay in the flat
    # build/examples/ root, so every per-config runtime directory points into the
    # category folder (the directory-scope CMAKE_RUNTIME_OUTPUT_DIRECTORY set in
    # CMakeLists.txt is what this target property overrides).
    set(_out_dir "${CMAKE_BINARY_DIR}/examples/${_folder}")
    set_target_properties(${target} PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${_out_dir}"
        RUNTIME_OUTPUT_DIRECTORY_DEBUG "${_out_dir}"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${_out_dir}"
        RUNTIME_OUTPUT_DIRECTORY_RELWITHDEBINFO "${_out_dir}"
        RUNTIME_OUTPUT_DIRECTORY_MINSIZEREL "${_out_dir}"
    )

    # Windows DLL resolution starts at the executable's directory; without the
    # bundled runtime beside the example, C:\Windows\System32\onnxruntime.dll
    # (API version 17) wins over external/onnxruntime (headers declare 30) and the
    # first Ort::Env construction crashes. Same reason as the loop in
    # CMakeLists.txt, extended to the per-category folders.
    if(WIN32 AND NOSP_HAVE_ONNXRUNTIME AND EXISTS "${ONNX_DLL}")
        add_custom_command(TARGET ${target} POST_BUILD
            COMMAND ${CMAKE_COMMAND} -E copy_if_different
                    "${ONNX_DLL}"
                    "$<TARGET_FILE_DIR:${target}>"
            COMMENT "Placing onnxruntime.dll beside ${target}"
        )
    endif()

    # -------------------------------------------------------------------------
    # Manifest row. Stored in GLOBAL properties rather than in a delimited list
    # because example titles and summaries contain commas, pipes and quotes.
    # -------------------------------------------------------------------------
    # Ordering convention: the pipeline-stage examples use ORDER = 100 * E-number
    # (E01 -> 100 ... E12 -> 1200) so the dashboard reads in pipeline order, and
    # the framework self-test sits before them at 50. The legacy demos take the
    # 5000 default and sort among themselves by target name.
    set(_order 5000)
    if(ARG_ORDER)
        set(_order "${ARG_ORDER}")
    endif()
    _nosp_order_key("${_order}" _order_key)

    if(ARG_NO_SMOKE)
        set(_smoke "false")
    else()
        set(_smoke "true")
    endif()
    if(ARG_VERIFY)
        set(_verify "true")
    else()
        set(_verify "false")
    endif()

    set_property(GLOBAL APPEND PROPERTY NOSP_EXAMPLE_ROWS "${target}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_CATEGORY "${ARG_CATEGORY}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_FOLDER "${_folder}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_TITLE "${ARG_TITLE}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_SUMMARY "${ARG_SUMMARY}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_KEYS "${ARG_KEYS}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_ORDER "${_order}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_ORDERKEY "${_order_key}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_EXAMPLE_ID "${ARG_EXAMPLE_ID}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_MOVED_FROM "${ARG_MOVED_FROM}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_SMOKE "${_smoke}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_VERIFY "${_verify}")
    set_property(GLOBAL PROPERTY NOSP_EX_${target}_SOURCES "${ARG_SOURCES}")

    # -------------------------------------------------------------------------
    # Tests. Created here so "every example has a smoke test" is structural: a
    # demo built without nosp_add_example cannot pass the manifest lint either.
    # -------------------------------------------------------------------------
    if(NOSP_BUILD_TESTS)
        if(NOT ARG_NO_SMOKE)
            # Run from the source root so external/3d/bunny.obj.txt resolves
            # through the examples' first relative-path candidate.
            add_test(NAME smoke_${target}
                COMMAND ${target} --smoke 30 ${ARG_SMOKE_ARGS}
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
            )
            # gui: --smoke opens a raylib window (needs a desktop + OpenGL 3.3), so a
            # headless runner excludes it with -LE gui (ci-workflow-minimal).
            set_tests_properties(smoke_${target} PROPERTIES
                TIMEOUT 180
                LABELS "smoke;examples;gui"
                PASS_REGULAR_EXPRESSION "SMOKE OK"
            )
            if(ARG_SMOKE_FIXTURES)
                set_tests_properties(smoke_${target} PROPERTIES FIXTURES_REQUIRED "${ARG_SMOKE_FIXTURES}")
            endif()
        endif()
        if(ARG_VERIFY)
            add_test(NAME verify_${target}
                COMMAND ${target} --verify-all-levels ${ARG_VERIFY_ARGS}
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
            )
            set_tests_properties(verify_${target} PROPERTIES
                TIMEOUT 900
                LABELS "verify;examples"
                PASS_REGULAR_EXPRESSION "VERIFY OK"
            )
            if(ARG_VERIFY_FIXTURES)
                set_tests_properties(verify_${target} PROPERTIES
                    FIXTURES_REQUIRED "${ARG_VERIFY_FIXTURES}")
            endif()
            # VERIFY examples are exactly the ExampleShell ones (the only
            # binaries that take --window). At 2560x1440 the HUD scale is 2, and
            # the shell fails a smoke run whose view or HUD pass leaves the rlgl
            # transform scaled (the 2026-10-16 scale^2 bug).
            add_test(NAME hud_scale_${target}
                COMMAND ${target} --smoke 30 --window 2560x1440
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
            )
            set_tests_properties(hud_scale_${target} PROPERTIES
                TIMEOUT 180
                LABELS "smoke;examples;gui"
                PASS_REGULAR_EXPRESSION "SMOKE OK"
                FAIL_REGULAR_EXPRESSION "HUD matrix leak"
            )
        endif()
    endif()
endfunction()

# -----------------------------------------------------------------------------
# nosp_write_examples_manifest: fold every registered example into one JSON file.
# -----------------------------------------------------------------------------
function(nosp_write_examples_manifest)
    get_property(_rows GLOBAL PROPERTY NOSP_EXAMPLE_ROWS)
    if(NOT _rows)
        return()
    endif()
    list(REMOVE_DUPLICATES _rows)

    set(_sortable "")
    foreach(_t IN LISTS _rows)
        get_property(_key GLOBAL PROPERTY NOSP_EX_${_t}_ORDERKEY)
        list(APPEND _sortable "${_key}|${_t}")
    endforeach()
    list(SORT _sortable)

    set(_entries "")
    set(_readme_rows "")
    set(_count 0)
    foreach(_entry IN LISTS _sortable)
        string(REPLACE "|" ";" _parts "${_entry}")
        list(GET _parts 1 _t)

        get_property(_category GLOBAL PROPERTY NOSP_EX_${_t}_CATEGORY)
        get_property(_folder   GLOBAL PROPERTY NOSP_EX_${_t}_FOLDER)
        get_property(_title    GLOBAL PROPERTY NOSP_EX_${_t}_TITLE)
        get_property(_summary  GLOBAL PROPERTY NOSP_EX_${_t}_SUMMARY)
        get_property(_keys     GLOBAL PROPERTY NOSP_EX_${_t}_KEYS)
        get_property(_order    GLOBAL PROPERTY NOSP_EX_${_t}_ORDER)
        get_property(_example  GLOBAL PROPERTY NOSP_EX_${_t}_EXAMPLE_ID)
        get_property(_moved    GLOBAL PROPERTY NOSP_EX_${_t}_MOVED_FROM)
        get_property(_smoke    GLOBAL PROPERTY NOSP_EX_${_t}_SMOKE)
        get_property(_verify   GLOBAL PROPERTY NOSP_EX_${_t}_VERIFY)

        _nosp_json_escape("${_title}"   _title_e)
        _nosp_json_escape("${_summary}" _summary_e)
        _nosp_json_escape("${_keys}"    _keys_e)
        _nosp_json_escape("${_category}" _category_e)
        _nosp_json_escape("${_moved}"   _moved_e)

        set(_exe "${_t}${CMAKE_EXECUTABLE_SUFFIX}")
        set(_rel "examples/${_folder}/${_exe}")

        if(_count GREATER 0)
            string(APPEND _entries ",\n")
        endif()
        string(APPEND _entries
            "    {\n"
            "      \"target\": \"${_t}\",\n"
            "      \"exe\": \"${_exe}\",\n"
            "      \"rel_path\": \"${_rel}\",\n"
            "      \"category\": \"${_category_e}\",\n"
            "      \"folder\": \"${_folder}\",\n"
            "      \"title\": \"${_title_e}\",\n"
            "      \"summary\": \"${_summary_e}\",\n"
            "      \"keys\": \"${_keys_e}\",\n"
            "      \"order\": ${_order},\n"
            "      \"example_id\": \"${_example}\",\n"
            "      \"moved_from\": \"${_moved_e}\",\n"
            "      \"smoke\": ${_smoke},\n"
            "      \"verify\": ${_verify}\n"
            "    }")
        # Same row, flat form: the old single-folder path -> the category path.
        # Used for build/examples/README.txt below.
        string(APPEND _readme_rows
            "build/examples/${_exe} -> build/${_rel}\n")
        math(EXPR _count "${_count} + 1")
    endforeach()

    set(_folders_json "")
    set(_first TRUE)
    foreach(_folder IN LISTS NOSP_EXAMPLE_CATEGORY_FOLDERS)
        if(_first)
            set(_first FALSE)
        else()
            string(APPEND _folders_json ", ")
        endif()
        string(APPEND _folders_json "\"${_folder}\"")
    endforeach()

    set(_json "{\n")
    string(APPEND _json "  \"version\": 1,\n")
    string(APPEND _json "  \"generated_by\": \"cmake/NospExamples.cmake\",\n")
    string(APPEND _json "  \"schema\": \"nosp.examples.manifest\",\n")
    string(APPEND _json "  \"categories\": [")
    set(_first TRUE)
    foreach(_label IN LISTS NOSP_EXAMPLE_CATEGORY_LABELS)
        nosp_example_category_folder("${_label}" _folder)
        _nosp_json_escape("${_label}" _label_e)
        if(_first)
            set(_first FALSE)
        else()
            string(APPEND _json ", ")
        endif()
        string(APPEND _json "{ \"label\": \"${_label_e}\", \"folder\": \"${_folder}\" }")
    endforeach()
    string(APPEND _json "],\n")
    string(APPEND _json "  \"category_folders\": [${_folders_json}],\n")
    string(APPEND _json "  \"count\": ${_count},\n")
    string(APPEND _json "  \"examples\": [\n${_entries}\n  ]\n}\n")

    file(MAKE_DIRECTORY "${CMAKE_BINARY_DIR}/examples")
    file(WRITE "${CMAKE_BINARY_DIR}/examples/examples_manifest.json" "${_json}")

    # -------------------------------------------------------------------------
    # build/examples/README.txt: the back-compat map from the old flat layout to
    # the category folders (plan_examples_category_folders.md section 1.2 item 6).
    # It is built from the same registered rows as the JSON above -- same sort
    # order, no timestamp -- so the two can never disagree and reconfiguring
    # twice writes byte-identical bytes.
    # -------------------------------------------------------------------------
    set(_readme "NOSP example executables: old flat path -> category path\n")
    string(APPEND _readme "\n")
    string(APPEND _readme "Generated by cmake/NospExamples.cmake at configure time; do not edit -- it is\n")
    string(APPEND _readme "deleted and rewritten on every configure. build/examples/examples_manifest.json\n")
    string(APPEND _readme "is the machine-readable source of truth for every example (target, exe,\n")
    string(APPEND _readme "category, folder, title, summary, keys, order, smoke, verify, rel_path); the\n")
    string(APPEND _readme "dashboard and the launcher read that file, not this one. This text file only\n")
    string(APPEND _readme "records where each executable moved from the old single examples/ folder.\n")
    string(APPEND _readme "\n")
    string(APPEND _readme "old flat path -> new category path\n")
    string(APPEND _readme "--------------------------------------------------------------------------------\n")
    string(APPEND _readme "${_readme_rows}")
    file(WRITE "${CMAKE_BINARY_DIR}/examples/README.txt" "${_readme}")

    # -------------------------------------------------------------------------
    # Stale flat-output cleanup. Before this feature every example was linked to
    # build/examples/<target><suffix>; after the migration the same target is
    # linked into build/examples/<folder>/<target><suffix>. Ninja does not
    # delete the old file -- it is no longer the output of any rule -- so a build
    # directory that predates the migration keeps a stale copy of every example
    # in the flat root, which is exactly the layout this plan forbids and the
    # lint flags ("no exe remains in the flat build/examples/ root"). CMake knows
    # the old path for each registered target, so remove the stale flat
    # duplicates here. Only the flat path is touched; the category-folder
    # executable the build writes is never removed.
    # -------------------------------------------------------------------------
    foreach(_t IN LISTS _rows)
        file(REMOVE "${CMAKE_BINARY_DIR}/examples/${_t}${CMAKE_EXECUTABLE_SUFFIX}")
    endforeach()

    # Every category folder exists and carries the runtime DLL, whether or not it
    # holds an example yet, so a folder that gains its first example does not
    # start out with a dll-resolution crash.
    foreach(_folder IN LISTS NOSP_EXAMPLE_CATEGORY_FOLDERS)
        set(_dir "${CMAKE_BINARY_DIR}/examples/${_folder}")
        file(MAKE_DIRECTORY "${_dir}")
        if(WIN32 AND NOSP_HAVE_ONNXRUNTIME AND EXISTS "${ONNX_DLL}")
            file(COPY "${ONNX_DLL}" DESTINATION "${_dir}")
        endif()
    endforeach()

    message(STATUS "NOSP: examples manifest -> ${CMAKE_BINARY_DIR}/examples/examples_manifest.json (${_count} examples)")
endfunction()

# Deferred so the manifest is written after every example is registered --
# including those declared by the cmake/examples/*.cmake fragments included near
# the end of CMakeLists.txt. No call site is required, so a new fragment can
# never forget it.
cmake_language(DEFER DIRECTORY "${CMAKE_SOURCE_DIR}" CALL nosp_write_examples_manifest)
