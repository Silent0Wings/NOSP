# =============================================================================
# Header self-containment smoke test (backlog: compile-smoke)
# =============================================================================
# nosp_add_header_smoke() globs every public header under include/nosp and
# writes one translation unit per header into ${CMAKE_BINARY_DIR}/header_smoke/.
# Each TU contains only `#include "nosp/<relative path>"`. The OBJECT library
# nosp_header_smoke compiles all of them, so a header that forgets an include,
# or a broken stub, fails the build instead of waiting for a consumer.
#
# Call it AFTER the dependency blocks at the top of CMakeLists.txt have run
# (raylib, and NOSP_TRACY_CLIENT_TARGET when Tracy is on), because the object
# library links them for their include directories.
#
# Exclusions: none today. No header #includes an onnxruntime header (ONNX types
# are forward-declared and the ORT paths sit behind NOSP_ENABLE_ONNXRUNTIME,
# which this smoke does not define). Tracy is guarded by NOSP_ENABLE_TRACY, so
# it is handled by linking the client target when enabled. If a header ever
# needs an optional dependency, skip it here with a message(STATUS ...).
#
# Files are written only when their content changes, so reconfiguring does not
# rebuild unchanged TUs. CONFIGURE_DEPENDS re-runs configure when a header is
# added or removed.
# =============================================================================

function(nosp_add_header_smoke)
    set(_nosp_hs_root "${PROJECT_SOURCE_DIR}/include")
    set(_nosp_hs_out "${CMAKE_BINARY_DIR}/header_smoke")
    file(MAKE_DIRECTORY "${_nosp_hs_out}")

    file(GLOB_RECURSE _nosp_hs_headers CONFIGURE_DEPENDS "${_nosp_hs_root}/nosp/*.hpp")
    list(SORT _nosp_hs_headers)

    set(_nosp_hs_sources "")
    foreach(_nosp_hs_hdr IN LISTS _nosp_hs_headers)
        # Relative include spelling, e.g. nosp/spatial/PartitionConfig.hpp
        file(RELATIVE_PATH _nosp_hs_rel "${_nosp_hs_root}" "${_nosp_hs_hdr}")
        # Flat TU name, e.g. nosp__spatial__PartitionConfig.cpp. "__" keeps
        # a/b_c.hpp and a_b/c.hpp apart; the FIND below refuses any collision
        # that remains, so no header is silently left untested.
        string(REPLACE "/" "__" _nosp_hs_flat "${_nosp_hs_rel}")
        string(REGEX REPLACE "\\.hpp$" ".cpp" _nosp_hs_flat "${_nosp_hs_flat}")
        set(_nosp_hs_tu "${_nosp_hs_out}/${_nosp_hs_flat}")
        list(FIND _nosp_hs_sources "${_nosp_hs_tu}" _nosp_hs_dup)
        if(NOT _nosp_hs_dup EQUAL -1)
            message(FATAL_ERROR "NOSP: Header smoke: two headers map to ${_nosp_hs_tu}; rename one")
        endif()

        file(CONFIGURE OUTPUT "${_nosp_hs_tu}"
             CONTENT "#include \"${_nosp_hs_rel}\"\n")
        list(APPEND _nosp_hs_sources "${_nosp_hs_tu}")
    endforeach()

    list(LENGTH _nosp_hs_sources _nosp_hs_count)
    message(STATUS "NOSP: Header smoke: ${_nosp_hs_count} self-containment TUs in ${_nosp_hs_out}")

    add_library(nosp_header_smoke OBJECT ${_nosp_hs_sources})
    set_target_properties(nosp_header_smoke PROPERTIES
        CXX_STANDARD 20
        CXX_STANDARD_REQUIRED ON
    )
    target_include_directories(nosp_header_smoke PRIVATE "${_nosp_hs_root}")
    target_link_libraries(nosp_header_smoke PRIVATE raylib nosp_warnings)
    if(DEFINED NOSP_TRACY_CLIENT_TARGET AND NOSP_TRACY_CLIENT_TARGET)
        target_link_libraries(nosp_header_smoke PRIVATE ${NOSP_TRACY_CLIENT_TARGET})
    endif()
endfunction()
