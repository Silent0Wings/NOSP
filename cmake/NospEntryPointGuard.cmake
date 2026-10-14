# =============================================================================
# NOSP entry-point guard (plan_cmake_glob_hygiene.md)
# =============================================================================
# A stray main() in a glob-fed source list silently changes a target's link:
# BenchmarkMain.cpp once re-entered the core glob and broke nosp_app. These
# functions make the entry-point count of every first-party target a
# configure-time assertion instead of a link-time surprise.
#
#   nosp_count_entry_points(<out_count> <out_files> [WITH_BENCHMARK_HEADER]
#                           FILES <file>...)
#       Counts the files that define `int main(` / `auto main(` / `wmain(`.
#       The `int|auto` prefix is required so GLSL `void main()` inside shader
#       string literals (src/render/InstancedRenderer.cpp) never matches.
#       WITH_BENCHMARK_HEADER also flags files including <benchmark/benchmark.h>,
#       which only the optional nosp_benchmark target can satisfy.
#       Results are cached per file for the configure run.
#
#   nosp_assert_entry_points(<target_name> <expected_count>
#                            [WITH_BENCHMARK_HEADER] FILES <file>...)
#       FATAL_ERROR naming every offending path when the count differs.
#
#   nosp_sweep_target_entry_points([EXEMPT <target>...])
#       Every first-party EXECUTABLE in the current directory scope must own
#       exactly one entry point; every first-party library must own none.
# =============================================================================

include_guard(GLOBAL)

# Returns 1 in <out_var> when <file> defines main(), 2 when it only includes
# <benchmark/benchmark.h>, 0 otherwise. Cached in a GLOBAL property.
function(_nosp_entry_point_kind out_var file)
    get_property(_is_cached GLOBAL PROPERTY "_NOSP_EP_KIND:${file}" SET)
    if(_is_cached)
        get_property(_cached GLOBAL PROPERTY "_NOSP_EP_KIND:${file}")
        set(${out_var} "${_cached}" PARENT_SCOPE)
        return()
    endif()
    set(_kind 0)
    if(EXISTS "${file}")
        file(READ "${file}" _text)
        set(_text "\n${_text}")
        if(_text MATCHES "[ \t\r\n](int|auto)[ \t\r\n]+(w)?main[ \t\r\n]*\\(")
            set(_kind 1)
        elseif(_text MATCHES "#[ \t]*include[ \t]*<benchmark/benchmark\\.h>")
            set(_kind 2)
        endif()
    endif()
    set_property(GLOBAL PROPERTY "_NOSP_EP_KIND:${file}" "${_kind}")
    set(${out_var} "${_kind}" PARENT_SCOPE)
endfunction()

function(nosp_count_entry_points out_count out_files)
    cmake_parse_arguments(PARSE_ARGV 2 _ep "WITH_BENCHMARK_HEADER" "" "FILES")
    set(_hits "")
    foreach(_f IN LISTS _ep_FILES)
        _nosp_entry_point_kind(_kind "${_f}")
        if(_kind EQUAL 1 OR (_ep_WITH_BENCHMARK_HEADER AND _kind EQUAL 2))
            list(APPEND _hits "${_f}")
        endif()
    endforeach()
    list(LENGTH _hits _n)
    set(${out_count} "${_n}" PARENT_SCOPE)
    set(${out_files} "${_hits}" PARENT_SCOPE)
endfunction()

function(nosp_assert_entry_points target_name expected_count)
    cmake_parse_arguments(PARSE_ARGV 2 _ep "WITH_BENCHMARK_HEADER" "" "FILES")
    set(_flag "")
    if(_ep_WITH_BENCHMARK_HEADER)
        set(_flag WITH_BENCHMARK_HEADER)
    endif()
    nosp_count_entry_points(_n _hits ${_flag} FILES ${_ep_FILES})
    if(NOT _n EQUAL expected_count)
        if(_hits)
            string(REPLACE ";" "\n  " _pretty "${_hits}")
        else()
            set(_pretty "(none)")
        endif()
        message(FATAL_ERROR
            "NOSP entry-point guard: target '${target_name}' must own exactly "
            "${expected_count} entry point(s), found ${_n}:\n  ${_pretty}\n"
            "A file defining main() (or requiring <benchmark/benchmark.h>) was "
            "added to or dropped from this target's source list. Give every "
            "entry point its own add_executable() target and list it in "
            "NOSP_ENTRY_POINT_SOURCES when it lives under a core-glob directory.")
    endif()
endfunction()

function(nosp_sweep_target_entry_points)
    cmake_parse_arguments(PARSE_ARGV 0 _sw "" "" "EXEMPT")
    get_property(_targets DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
                 PROPERTY BUILDSYSTEM_TARGETS)
    set(_checked 0)
    foreach(_tgt IN LISTS _targets)
        if(_tgt MATCHES "::" OR _tgt IN_LIST _sw_EXEMPT)
            continue()
        endif()
        get_target_property(_type "${_tgt}" TYPE)
        if(_type STREQUAL "EXECUTABLE")
            set(_expected 1)
        elseif(_type MATCHES "^(STATIC|SHARED|MODULE|OBJECT)_LIBRARY$")
            set(_expected 0)
        else()
            continue()
        endif()
        get_target_property(_srcs "${_tgt}" SOURCES)
        get_target_property(_srcdir "${_tgt}" SOURCE_DIR)
        set(_files "")
        foreach(_s IN LISTS _srcs)
            # Generator expressions (e.g. $<TARGET_OBJECTS:...>) are not files.
            if(_s MATCHES "^\\$<" OR NOT _s MATCHES "\\.(c|cc|cpp|cxx)$")
                continue()
            endif()
            if(NOT IS_ABSOLUTE "${_s}")
                set(_s "${_srcdir}/${_s}")
            endif()
            list(APPEND _files "${_s}")
        endforeach()
        nosp_assert_entry_points("${_tgt}" ${_expected} FILES ${_files})
        math(EXPR _checked "${_checked} + 1")
    endforeach()
    message(STATUS "NOSP: entry-point guard checked ${_checked} first-party targets")
endfunction()
