# =============================================================================
# Header-only third-party dependencies as INTERFACE targets
# (cmake-target-architecture: third-party-interface-targets)
# =============================================================================
# One place names each vendored header-only library's include directory, so a
# target that needs one links `nosp::<name>` instead of repeating the path (the
# old per-executable lists drifted: nosp_benchmark once lacked the Octree and
# Indexicon directories that nosp_app had). Every directory is SYSTEM, so
# vendored warnings never enter the first-party -Werror budget.
#
#   nosp::octree        external/Octree/{include,single_include}  (attcs/Octree)
#   nosp::bvh           external/bvh/src                          (madmann91/bvh)
#   nosp::spatial_hash  external/sparse_spatial_hash/include
#   nosp::indexicon     external/Indexicon-Spatial-Library-main/indexes
#
# A missing directory is not an error here: the targets that actually include
# a library fail at compile time with the header name, which is the clearer
# message (scripts/setup_dependencies.ps1 fetches them).
# =============================================================================

function(_nosp_header_only_target name)
    add_library(nosp_${name} INTERFACE)
    add_library(nosp::${name} ALIAS nosp_${name})
    target_include_directories(nosp_${name} SYSTEM INTERFACE ${ARGN})
endfunction()

_nosp_header_only_target(octree
    "${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include"
    "${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/single_include")
_nosp_header_only_target(bvh
    "${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src")
_nosp_header_only_target(spatial_hash
    "${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include")
_nosp_header_only_target(indexicon
    "${CMAKE_CURRENT_SOURCE_DIR}/external/Indexicon-Spatial-Library-main/indexes")
