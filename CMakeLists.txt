cmake_minimum_required(VERSION 3.20)
project(NOSP LANGUAGES C CXX)

# MinGW runtime linkage (found 2026-10-06 while wiring bunny-ground-truth-
# dataset): every executable imported libstdc++-6 / libgcc_s_seh-1 /
# libwinpthread-1 dynamically, and on a stock Windows PATH Git's older
# C:/Program Files/Git/mingw64/bin/libstdc++-6.dll is found first, so the
# tools died with 0xC0000139 (entry point not found) whenever they were not
# launched from an MSYS2 UCRT64 shell -- e.g. from Python subprocess or
# PowerShell. Linking the GCC runtime statically makes every binary depend
# only on Windows system DLLs (plus onnxruntime.dll, an imported target).
if(MINGW)
    add_link_options(-static)
    # Reproducible binaries (found 2026-10-17): the MinGW linker writes the link
    # time into every PE header (TimeDateStamp), so relinking UNCHANGED objects
    # changed the sha256 -- and the playground integrity check (which records
    # tool sha256s) voided verdicts on every relink. No timestamp -> identical
    # objects link to identical bytes.
    add_link_options(-Wl,--no-insert-timestamp)
endif()

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

# Default output directory structure under build/
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin")
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# Options
option(NOSP_BUILD_BENCHMARKS "Build Google Benchmark test runner" ON)
option(NOSP_ENABLE_TRACY "Enable Tracy profiler instrumentation" OFF)
option(NOSP_BUILD_TESTS "Build unit tests" ON)
option(NOSP_E2E "Register the pipeline_e2e acceptance suite (needs tools/training/.venv)" ON)
# Stage 3 warnings-as-errors gate (plan_strict_warning_flags_enforcement).
# ON by default so the "zero warnings under MSVC /W4 and Clang -Wall -Wextra"
# criterion cannot regress silently. Escape hatch for local bring-up:
#   cmake -B <dir> -S . -DNOSP_WARNINGS_AS_ERRORS=OFF
# which keeps the warning level but downgrades diagnostics from errors to
# warnings. Only first-party targets are affected (see the policy block below).
option(NOSP_WARNINGS_AS_ERRORS "Treat first-party warnings as errors (/WX, -Werror)" ON)

# =============================================================================
# First-party warning policy (plan_strict_warning_flags_enforcement)
# =============================================================================
# FLAGS:  MSVC        -> /W4 /permissive-   (+ /WX   when NOSP_WARNINGS_AS_ERRORS=ON)
#         GCC/Clang   -> -Wall -Wextra      (+ -Werror when NOSP_WARNINGS_AS_ERRORS=ON)
#
# SCOPE:  first-party targets ONLY (nosp_app, nosp_benchmark, every nosp_*_tests
#         executable, every tool, every example). The flags live on the
#         nosp_warnings INTERFACE target and are attached PER TARGET -- either
#         explicitly via `target_link_libraries(<t> PRIVATE nosp_warnings)`,
#         inside nosp_add_example() (so every example declared through it
#         inherits them for free), or via the first-party attachment sweep at
#         the end of this file that links the policy into every remaining
#         first-party target automatically, so none can escape the budget.
#         There is deliberately NO directory-scope add_compile_options(): directory
#         flags would leak into every FetchContent / add_subdirectory project
#         (raylib, Google Benchmark, Tracy, GoogleTest) and turn upstream
#         warnings into our errors.
#
# THIRD-PARTY IS EXEMPT: vendored/fetched code has no warning budget in this
#         repository. Every third-party include path is attached with SYSTEM
#         (target_include_directories(<t> SYSTEM ...) for the vendored
#         `external/...` trees, and the SYSTEM target property on raylib so its
#         interface includes are -isystem / /external:I for every consumer), so
#         upstream diagnostics never enter the budget. Fetched subprojects never
#         see nosp_warnings at all: it is only ever linked PRIVATE into
#         first-party targets, so it cannot propagate into them.
#
# GATE TOGGLE: NOSP_WARNINGS_AS_ERRORS (default ON) adds /WX (MSVC) or -Werror
#         (GCC/Clang) to nosp_warnings. Turning it OFF keeps /W4 or
#         -Wall -Wextra but stops promoting warnings to errors -- the
#         documented escape hatch for toolchain bring-up. The gate lives in
#         nosp_warnings, so flipping the option reconfigures every first-party
#         target at once and never touches third-party targets.
# =============================================================================
add_library(nosp_warnings INTERFACE)
if(MSVC)
    target_compile_options(nosp_warnings INTERFACE /W4 /permissive-)
    # C4996 flags portable CRT calls (fopen, sscanf, strncpy, getenv) in favour of
    # the MSVC-only *_s variants, which GCC/Clang lack; the portable calls stay.
    target_compile_definitions(nosp_warnings INTERFACE _CRT_SECURE_NO_WARNINGS)
else()
    target_compile_options(nosp_warnings INTERFACE -Wall -Wextra)
endif()
if(NOSP_WARNINGS_AS_ERRORS)
    if(MSVC)
        target_compile_options(nosp_warnings INTERFACE /WX)
    else()
        target_compile_options(nosp_warnings INTERFACE -Werror)
    endif()
endif()

# -----------------------------------------------------------------------------
# Tracy Profiler Wiring (NOSP_ENABLE_TRACY)
# -----------------------------------------------------------------------------
# The switch above only names the feature; this block is what makes it real.
#
# ON  — fetch the Tracy client at a pinned tag, define TRACY_ENABLE and
#       NOSP_ENABLE_TRACY=1 for every target in this directory, and link the
#       Tracy client. `NOSP_ENABLE_TRACY=1` is what
#       include/nosp/benchmark/ProfilingHooks.hpp tests before including
#       <tracy/TracyC.h>; `TRACY_ENABLE` is what that header asserts is present
#       (without it the header #errors, by design). Both are defined at
#       DIRECTORY scope rather than per target: ProfilingHooks.hpp is compiled
#       into every target, and a target that observed a different TRACY_ENABLE
#       value than the one Tracy's client library was built with would disagree
#       about the TracyC ABI.
#
# OFF — the default. Nothing in this block runs: no FetchContent declaration,
#       no download, no network access during configure, no extra definitions,
#       and every NOSP_PROFILE_* macro stays `((void)0)` (see ProfilingHooks.hpp).
#       The guard is therefore safe for offline configuration.
if(NOSP_ENABLE_TRACY)
    # Self-sufficient include: the benchmark and raylib blocks below also pull in
    # FetchContent, but only inside their own conditionals, so this block must
    # not depend on them having run.
    include(FetchContent)

    FetchContent_Declare(
        tracy
        GIT_REPOSITORY https://github.com/wolfpld/tracy.git
        GIT_TAG v0.11.1
    )
    # Tracy's own switch must be ON or the fetched client compiles without
    # instrumentation while our call sites believe it is enabled. Pinned here so
    # the two sides can never disagree.
    set(TRACY_ENABLE ON CACHE BOOL "Tracy client instrumentation" FORCE)
    FetchContent_MakeAvailable(tracy)

    # Tracy exports the client as Tracy::TracyClient (alias of the TracyClient
    # target) in current revisions; keep a fallback for older ones instead of
    # hard-coding one spelling.
    if(TARGET Tracy::TracyClient)
        set(NOSP_TRACY_CLIENT_TARGET Tracy::TracyClient)
    elseif(TARGET TracyClient)
        set(NOSP_TRACY_CLIENT_TARGET TracyClient)
    else()
        message(FATAL_ERROR
            "NOSP: NOSP_ENABLE_TRACY=ON, but the fetched Tracy project exported "
            "neither 'Tracy::TracyClient' nor 'TracyClient'.")
    endif()

    add_compile_definitions(TRACY_ENABLE NOSP_ENABLE_TRACY=1)

    # Directory-scope link so every target created below — nosp_app, the
    # benchmarks, the demos — resolves the TracyC symbols emitted by
    # NOSP_PROFILE_ZONE / ProfilingHooks.cpp. Linking the target also delivers
    # its public include directory, which is how <tracy/TracyC.h> is found.
    link_libraries(${NOSP_TRACY_CLIENT_TARGET})

    message(STATUS "NOSP: Tracy profiling ENABLED (TRACY_ENABLE, target ${NOSP_TRACY_CLIENT_TARGET})")
else()
    message(STATUS "NOSP: Tracy profiling disabled (NOSP_PROFILE_ZONE compiles to no-ops)")
endif()

# Include directories. The vendored `external` tree is third-party and is
# attached SYSTEM (Stage 1 SYSTEM audit of plan_strict_warning_flags_
# enforcement): its diagnostics must never enter the first-party warning budget.
include_directories(
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)
include_directories(SYSTEM
    ${CMAKE_CURRENT_SOURCE_DIR}/external
)

# -----------------------------------------------------------------------------
# Raylib Dependency
# -----------------------------------------------------------------------------
# OpenGL 4.3 (owner, 2026-11-21, owner_decisions item 231): the runnable winners in nosp_app need
# compute shaders, shader storage buffers and indirect draws, which raylib's rlgl only exposes with
# GRAPHICS_API_OPENGL_43. Every engine target shares this raylib build.
set(OPENGL_VERSION "4.3" CACHE STRING "raylib OpenGL version (the runnable winners need 4.3)" FORCE)
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/external/raylib/CMakeLists.txt")
    message(STATUS "NOSP: Using local Raylib source in external/raylib")
    set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
    set(BUILD_GAMES OFF CACHE BOOL "" FORCE)
    add_subdirectory(external/raylib EXCLUDE_FROM_ALL)
else()
    message(STATUS "NOSP: Fetching Raylib via FetchContent")
    include(FetchContent)
    FetchContent_Declare(
        raylib
        GIT_REPOSITORY https://github.com/raysan5/raylib.git
        GIT_TAG debc1f6b1f86ca12119824f15974758d2d875394  # raylib 6.2-45 (6.5-dev), the master revision build/ and the gcc / debug variants fetched
    )
    set(BUILD_EXAMPLES OFF CACHE BOOL "" FORCE)
    set(BUILD_GAMES OFF CACHE BOOL "" FORCE)
    FetchContent_MakeAvailable(raylib)
endif()

# Stage 1 SYSTEM audit (plan_strict_warning_flags_enforcement): raylib is
# third-party, so every consumer must see its interface include directories
# (raylib.h, raymath.h, ...) as SYSTEM. Without this, raylib header diagnostics
# -- e.g. -Wmissing-field-initializers from raymath.h reached through
# nosp/Core.hpp -- would enter the first-party warning budget and fail the
# -Werror gate. The SYSTEM target property is what makes CMake emit
# -isystem / /external:I for the raylib interface includes of every consumer;
# fetched subprojects are unaffected (they do not link nosp_warnings at all).
set_property(TARGET raylib PROPERTY SYSTEM TRUE)

# -----------------------------------------------------------------------------
# ONNX Runtime Dependency (C++ API)
# -----------------------------------------------------------------------------
if(NOT DEFINED ONNXRUNTIME_ROOT)
    set(ONNXRUNTIME_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/external/onnxruntime")
endif()

if(EXISTS "${ONNXRUNTIME_ROOT}/include/onnxruntime_cxx_api.h")
    message(STATUS "NOSP: Found ONNX Runtime at ${ONNXRUNTIME_ROOT}")
    add_library(onnxruntime SHARED IMPORTED)

    if(WIN32)
        if(EXISTS "${ONNXRUNTIME_ROOT}/lib/onnxruntime.lib")
            set(ONNX_IMPLIB "${ONNXRUNTIME_ROOT}/lib/onnxruntime.lib")
        else()
            set(ONNX_IMPLIB "${ONNXRUNTIME_ROOT}/bin/onnxruntime.lib")
        endif()

        if(EXISTS "${ONNXRUNTIME_ROOT}/bin/onnxruntime.dll")
            set(ONNX_DLL "${ONNXRUNTIME_ROOT}/bin/onnxruntime.dll")
        else()
            set(ONNX_DLL "${ONNXRUNTIME_ROOT}/lib/onnxruntime.dll")
        endif()

        set_target_properties(onnxruntime PROPERTIES
            IMPORTED_IMPLIB "${ONNX_IMPLIB}"
            IMPORTED_LOCATION "${ONNX_DLL}"
            INTERFACE_INCLUDE_DIRECTORIES "${ONNXRUNTIME_ROOT}/include"
        )
    else()
        set_target_properties(onnxruntime PROPERTIES
            IMPORTED_LOCATION "${ONNXRUNTIME_ROOT}/lib/libonnxruntime.so"
            INTERFACE_INCLUDE_DIRECTORIES "${ONNXRUNTIME_ROOT}/include"
        )
    endif()
    set(NOSP_HAVE_ONNXRUNTIME TRUE)

    # Windows DLL resolution starts at the EXECUTABLE's directory, then falls
    # back to the system directory. Test binaries run from ${CMAKE_BINARY_DIR}/tests
    # and demos from /bin and /examples; without the bundled DLL beside them,
    # C:\Windows\System32\onnxruntime.dll (1.17.1, API versions up to 17) wins
    # over external/onnxruntime (headers declare ORT_API_VERSION 30), and the
    # first Ort::Env construction crashes with an access violation instead of
    # running. Copy the bundled runtime into every runtime-output directory so
    # the process loads the DLL the headers were taken from. Re-copied at each
    # configure; POST_BUILD-free on purpose so it also covers targets that are
    # up to date.
    if(WIN32 AND EXISTS "${ONNX_DLL}")
        # build/examples/ itself holds no executable any more: examples live in
        # category sub-folders, which cmake/NospExamples.cmake supplies with the
        # DLL (audit_20261006-182259, W7: the flat copy was a stale leftover).
        foreach(_nosp_dll_dir
                "${CMAKE_BINARY_DIR}/tests"
                "${CMAKE_BINARY_DIR}/bin")
            file(MAKE_DIRECTORY "${_nosp_dll_dir}")
            file(COPY "${ONNX_DLL}" DESTINATION "${_nosp_dll_dir}")
        endforeach()
    endif()
else()
    message(STATUS "NOSP: ONNX Runtime not detected in external/onnxruntime. Neural inference is unavailable: CreateModel2LUTBridge returns nullptr. The deterministic mock is opt-in only, via OnnxSessionConfig::useMockBackend.")
    set(NOSP_HAVE_ONNXRUNTIME FALSE)
endif()

# nosp_add_perf_test(<test_name> <target>)  (plan_perf_budget_tests_serial.md)
# Wall-clock budgets never run in the default suite: the executable re-runs its
# timed sections under `--perf` as <test_name>_perf, serial and labelled `perf`
# (budget formula and best-of-5 helper: tests/PerfHarness.hpp). The default,
# load-independent correctness invocation is `ctest -LE perf`.
function(nosp_add_perf_test test_name target)
    add_test(NAME ${test_name}_perf COMMAND ${target} --perf)
    set_tests_properties(${test_name}_perf PROPERTIES LABELS "perf" RUN_SERIAL TRUE TIMEOUT 300)
endfunction()

# nosp_register_onnx_test(<test_name> <target>)  (plan_onnx_test_dll_shadowing.md)
# Every CTest whose executable links onnxruntime goes through this helper:
#   * POST_BUILD copy of the bundled DLL beside the executable, so a clean tree
#     never falls back to C:\Windows\System32\onnxruntime.dll (1.17.x) even if
#     the configure-time copy above was deleted;
#   * SKIP_RETURN_CODE 77: a test whose ORT contract checks were skipped on a
#     headers/DLL skew returns 77 and shows as "Skipped", never quietly green.
function(nosp_register_onnx_test test_name target)
    set_tests_properties(${test_name} PROPERTIES SKIP_RETURN_CODE 77)
    if(WIN32 AND NOSP_HAVE_ONNXRUNTIME AND EXISTS "${ONNX_DLL}")
        add_custom_command(TARGET ${target} POST_BUILD
            COMMAND ${CMAKE_COMMAND} -E copy_if_different
                    "${ONNX_DLL}" "$<TARGET_FILE_DIR:${target}>"
            VERBATIM)
    endif()
endfunction()

# -----------------------------------------------------------------------------
# Example target helper, category folders and the generated examples manifest
# (plan_examples_category_folders.md). Included here -- after raylib and ONNX
# Runtime exist, before any example is declared -- so both the demo block below
# and the cmake/examples/*.cmake fragments at the end of this file can call
# nosp_add_example(). The interface is documented at the top of that file and is
# frozen: the folder, the smoke test, the DLL copy and the manifest row all
# derive from the CATEGORY passed there.
# -----------------------------------------------------------------------------
include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/HeaderSmoke.cmake")
nosp_add_header_smoke()
include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/NospExamples.cmake")

# -----------------------------------------------------------------------------
# Source Files Discovery
# -----------------------------------------------------------------------------
# mesh-asset-pipeline: nosp_datagen must load the canonical Stanford Bunny
# headless and report its triangle count and bounds (the backlog entry's
# Done-when). Guarded so configuration stays valid before the loader lands.
set(NOSP_MESH_ASSET_SOURCES "")
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/render/MeshAsset.cpp")
    list(APPEND NOSP_MESH_ASSET_SOURCES src/render/MeshAsset.cpp)
endif()

include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/NospEntryPointGuard.cmake")

file(GLOB_RECURSE NOSP_CORE_SOURCES CONFIGURE_DEPENDS
    "${CMAKE_CURRENT_SOURCE_DIR}/src/camera/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/neural/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/render/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/benchmark/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/scene/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/features/*.cpp"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/ui/*.cpp"
)

# Every entry point living under a core-glob directory, listed explicitly
# (plan_cmake_glob_hygiene.md): exclusion by name pattern alone is brittle --
# renaming BenchmarkGuiDemo.cpp would have put a second main() back into
# nosp_app. Each file here owns its own add_executable() target. The agreement
# check below fails configuration when this list and the files that actually
# define main() differ; tests/lint/test_cmake_entry_point_allowlist.py checks
# the same rule without configuring.
set(NOSP_ENTRY_POINT_SOURCES
    src/benchmark/BenchmarkGuiDemo.cpp
    src/benchmark/BenchmarkMain.cpp
    src/camera/OrbitRigDemo.cpp
    src/camera/TrajectorySmootherDemo.cpp
    src/camera/ViewpointProfilerDemo.cpp
    src/neural/NeuralRuntimeDemo.cpp
    src/render/InstancedRendererDemo.cpp
    src/render/MeshViewerDemo.cpp
    src/render/PartitionGizmoDemo.cpp
    src/render/TelemetryHudDemo.cpp
    src/render/ViewerPresetsDemo.cpp
    src/render/SplatViewerDemo.cpp
    src/render/ViewpointRadarDemo.cpp
    src/render/example/FrameworkSelftestExample.cpp
    src/spatial/DatagenMain.cpp
    src/spatial/HeadroomEvaluatorDemo.cpp
    src/spatial/MeshSplitterDemo.cpp
    src/spatial/NOSPNeuralIndexDemo.cpp
    src/spatial/OptimalSliceEvaluatorDemo.cpp
    src/spatial/OrientedSplitDemo.cpp
    src/spatial/SplatDatagenMain.cpp
    src/spatial/TinyBVHDemo.cpp
)

# Agreement check 1: the explicit list == the glob files that define main().
nosp_count_entry_points(_nosp_glob_ep_count _nosp_glob_ep_files FILES ${NOSP_CORE_SOURCES})
set(_nosp_ep_unlisted "")
foreach(_nosp_ep IN LISTS _nosp_glob_ep_files)
    file(RELATIVE_PATH _nosp_ep_rel "${CMAKE_CURRENT_SOURCE_DIR}" "${_nosp_ep}")
    if(NOT _nosp_ep_rel IN_LIST NOSP_ENTRY_POINT_SOURCES)
        list(APPEND _nosp_ep_unlisted "${_nosp_ep_rel}")
    endif()
endforeach()
set(_nosp_ep_stale "")
foreach(_nosp_ep_rel IN LISTS NOSP_ENTRY_POINT_SOURCES)
    nosp_count_entry_points(_nosp_ep_n _nosp_ep_hit FILES "${CMAKE_CURRENT_SOURCE_DIR}/${_nosp_ep_rel}")
    if(NOT _nosp_ep_n EQUAL 1)
        list(APPEND _nosp_ep_stale "${_nosp_ep_rel}")
    endif()
endforeach()
if(_nosp_ep_unlisted OR _nosp_ep_stale)
    string(REPLACE ";" "\n  " _nosp_ep_unlisted_pretty "${_nosp_ep_unlisted}")
    string(REPLACE ";" "\n  " _nosp_ep_stale_pretty "${_nosp_ep_stale}")
    message(FATAL_ERROR
        "NOSP: NOSP_ENTRY_POINT_SOURCES disagrees with the source tree.\n"
        "Define main() but are NOT listed (add them to NOSP_ENTRY_POINT_SOURCES "
        "and give each its own add_executable target):\n  ${_nosp_ep_unlisted_pretty}\n"
        "Listed but missing or without main() (remove them from "
        "NOSP_ENTRY_POINT_SOURCES):\n  ${_nosp_ep_stale_pretty}")
endif()

foreach(_nosp_ep_rel IN LISTS NOSP_ENTRY_POINT_SOURCES)
    list(REMOVE_ITEM NOSP_CORE_SOURCES "${CMAKE_CURRENT_SOURCE_DIR}/${_nosp_ep_rel}")
endforeach()

# Second layer: the legacy name/directory filters stay as a safety net.
# Agreement check 2: a name-pattern match must never be an unlisted file, or
# the pattern would be silently excluding a non-entry-point source.
set(_nosp_ep_pattern_only ${NOSP_CORE_SOURCES})
list(FILTER _nosp_ep_pattern_only INCLUDE REGEX ".*(Demo|DatagenMain|BenchmarkMain)\\.cpp$")
if(_nosp_ep_pattern_only)
    string(REPLACE ";" "\n  " _nosp_ep_pattern_pretty "${_nosp_ep_pattern_only}")
    message(FATAL_ERROR
        "NOSP: file(s) match an entry-point name pattern (*Demo.cpp, "
        "*DatagenMain.cpp, *BenchmarkMain.cpp) but are not in "
        "NOSP_ENTRY_POINT_SOURCES and define no main():\n  ${_nosp_ep_pattern_pretty}\n"
        "Rename the file, or add a main() and list it in NOSP_ENTRY_POINT_SOURCES.")
endif()
list(FILTER NOSP_CORE_SOURCES EXCLUDE REGEX ".*Demo\\.cpp$")
list(FILTER NOSP_CORE_SOURCES EXCLUDE REGEX ".*DatagenMain\\.cpp$")
# BenchmarkMain.cpp also includes <benchmark/benchmark.h>, which only the
# optional nosp_benchmark target provides.
list(FILTER NOSP_CORE_SOURCES EXCLUDE REGEX ".*BenchmarkMain\\.cpp$")
# The example step-player framework and the pipeline-stage example models
# (plan_example_step_player_framework.md, plan_pipeline_stage_examples.md) live
# under src/render/example/** but compile into their own library / example
# targets, never into the nosp_app core glob.
list(FILTER NOSP_CORE_SOURCES EXCLUDE REGEX "src/render/example/")

# Entry-point guard: the core sources own zero entry points and never require
# <benchmark/benchmark.h>. Every other first-party target is checked by
# nosp_sweep_target_entry_points() at the end of this file.
nosp_assert_entry_points(NOSP_CORE_SOURCES 0 WITH_BENCHMARK_HEADER FILES ${NOSP_CORE_SOURCES})

# -----------------------------------------------------------------------------
# Core library (cmake-target-architecture: core-library-target)
# -----------------------------------------------------------------------------
# NOSP_CORE_SOURCES compile ONCE into nosp_core; nosp_app, nosp_benchmark,
# nosp_view_depth_ab, nosp_runtime_replay(_tests), nosp_structsel and
# nosp_retrain_e2e link it instead of recompiling the glob each. Usage
# requirements are PUBLIC so a consumer gets the same include dirs and the
# same NOSP_ENABLE_ONNXRUNTIME value the library was compiled with (an ODR
# mismatch otherwise: DynamicPartitionController's layout depends on it).
# Test targets that compile a hand-picked subset of src/ are unchanged.
include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/ThirdParty.cmake")
add_library(nosp_core STATIC ${NOSP_CORE_SOURCES})
target_include_directories(nosp_core PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)
target_include_directories(nosp_core SYSTEM PUBLIC
    ${CMAKE_CURRENT_SOURCE_DIR}/external
)
target_link_libraries(nosp_core PUBLIC
    raylib nosp::octree nosp::bvh nosp::spatial_hash nosp::indexicon
)
if(NOSP_HAVE_ONNXRUNTIME)
    target_link_libraries(nosp_core PUBLIC onnxruntime)
    target_compile_definitions(nosp_core PUBLIC NOSP_ENABLE_ONNXRUNTIME=1)
endif()

# -----------------------------------------------------------------------------
# Main Interactive Raylib Application Target
# -----------------------------------------------------------------------------
add_executable(nosp_app
    src/main.cpp
)
target_link_libraries(nosp_app PRIVATE nosp_core)

target_include_directories(nosp_app PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)
target_include_directories(nosp_app SYSTEM PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/external
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Indexicon-Spatial-Library-main/indexes
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/single_include
    ${CMAKE_CURRENT_SOURCE_DIR}/external/onnxruntime/include
)
# Third-party adapter headers (baseline-static-partitioner), SYSTEM so their
# warnings never enter the repo's warning budget.
target_include_directories(nosp_app SYSTEM PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
    ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src
)

target_link_libraries(nosp_app PRIVATE raylib)

if(NOSP_HAVE_ONNXRUNTIME)
    target_link_libraries(nosp_app PRIVATE onnxruntime)
    target_compile_definitions(nosp_app PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)

    # Copy DLL to output directory on Windows
    if(WIN32 AND EXISTS "${ONNX_DLL}")
        add_custom_command(TARGET nosp_app POST_BUILD
            COMMAND ${CMAKE_COMMAND} -E copy_if_different
            "${ONNX_DLL}"
            "$<TARGET_FILE_DIR:nosp_app>"
        )
    endif()
endif()

if(WIN32)
    target_link_libraries(nosp_app PRIVATE winmm comdlg32)
    # FileDialogWin.cpp (GetOpenFileNameW) lives in nosp_core, so every user of the core links comdlg32 too.
    target_link_libraries(nosp_core PUBLIC comdlg32)
    # The Export model folder picker (IFileOpenDialog, SHGetKnownFolderItem) is COM and the shell.
    target_link_libraries(nosp_core PUBLIC ole32 shell32 uuid)
endif()

# NOSP's version for the session export's export.json: the installer manifest's product version (read only here).
set(_nosp_manifest_file "${CMAKE_CURRENT_SOURCE_DIR}/tools/package/package_manifest.json")
set(NOSP_VERSION_STRING "unknown")
if(EXISTS "${_nosp_manifest_file}")
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${_nosp_manifest_file}")
    file(READ "${_nosp_manifest_file}" _nosp_manifest_text)
    string(JSON _nosp_manifest_version ERROR_VARIABLE _nosp_manifest_error GET "${_nosp_manifest_text}" product version)
    if(NOT _nosp_manifest_error)
        set(NOSP_VERSION_STRING "${_nosp_manifest_version}")
    endif()
endif()
set_source_files_properties(src/ui/SessionExport.cpp PROPERTIES COMPILE_DEFINITIONS "NOSP_VERSION=\"${NOSP_VERSION_STRING}\"")

# -----------------------------------------------------------------------------
# Google Benchmark Microbenchmark Target (Optional)
# -----------------------------------------------------------------------------
if(NOSP_BUILD_BENCHMARKS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/benchmark/BenchmarkMain.cpp")
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/external/benchmark")
        set(FETCHCONTENT_SOURCE_DIR_BENCHMARK "${CMAKE_CURRENT_SOURCE_DIR}/external/benchmark" CACHE PATH "" FORCE)
    endif()
    include(FetchContent)
    # benchmark-option-default-alignment (plan Stage 2 Item 2): offline must be
    # an explicit, named failure, never an opaque FetchContent error. Without
    # network access, a pre-populated external/benchmark or an already
    # populated _deps copy is required.
    if(FETCHCONTENT_FULLY_DISCONNECTED
       AND NOT FETCHCONTENT_SOURCE_DIR_BENCHMARK
       AND NOT EXISTS "${FETCHCONTENT_BASE_DIR}/benchmark-src/CMakeLists.txt")
        message(FATAL_ERROR
            "google/benchmark could not be fetched (offline?). Configure with "
            "-DNOSP_BUILD_BENCHMARKS=OFF or populate external/benchmark.")
    endif()
    FetchContent_Declare(
        benchmark
        GIT_REPOSITORY https://github.com/google/benchmark.git
        GIT_TAG v1.8.3
    )
    set(BENCHMARK_ENABLE_TESTING OFF CACHE BOOL "" FORCE)
    # google/benchmark defaults BENCHMARK_ENABLE_WERROR=ON, building the FETCHED
    # upstream sources with -Werror. Newer compilers then break the ON path on
    # warnings in upstream code itself (observed: GCC 16 -Werror=switch on
    # `CacheUnknown` in sysinfo.cc). Upstream warnings must not be errors.
    set(BENCHMARK_ENABLE_WERROR OFF CACHE BOOL "" FORCE)
    FetchContent_MakeAvailable(benchmark)

    add_executable(nosp_benchmark
        src/benchmark/BenchmarkMain.cpp
    )
    target_link_libraries(nosp_benchmark PRIVATE nosp_core)
    target_include_directories(nosp_benchmark PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_benchmark SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Indexicon-Spatial-Library-main/indexes
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/single_include
    )
    target_include_directories(nosp_benchmark SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src
    )
    target_link_libraries(nosp_benchmark PRIVATE benchmark::benchmark raylib)
    if(NOSP_BUILD_TESTS)
        # performance-acceptance-gate `measured-inputs`: the gate refuses unmeasured / tampered inputs.
        add_test(NAME gate_inputs_refusal
            COMMAND "${CMAKE_COMMAND}" "-DBENCH=$<TARGET_FILE:nosp_benchmark>" "-DOUT=${CMAKE_BINARY_DIR}/gate_inputs_test"
                    -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark/gate_inputs.cmake")
    endif()
    if(NOSP_HAVE_ONNXRUNTIME)
        target_link_libraries(nosp_benchmark PRIVATE onnxruntime)
        target_compile_definitions(nosp_benchmark PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
    endif()
endif()

# -----------------------------------------------------------------------------
# Headless View-Depth A/B Micro-Harness (view-depth-headless-ab-benchmark)
# -----------------------------------------------------------------------------
# `nosp_view_depth_ab` answers the A4 question of
# .ignore/todo/todo_benchmarking.md: with set-exact BruteForceIndex parity in
# both modes, is NOSPNeuralIndex view-depth mode a net cost? It times
# SetView vs Query, view-depth OFF vs ON, over the same seeded poses,
# headlessly (tools/bench/view_depth_ab.cpp never calls InitWindow), writing
# per-call rows to CSV; tools/bench/view_depth_ab_analyze.py turns the CSV
# into .ignore/benchmark_results/view_depth_ab.md.
#
# Deliberately NOT gated on NOSP_BUILD_BENCHMARKS: this is a plain
# std::chrono harness with no google/benchmark dependency, so the target and
# its CTest smoke must configure/build/pass with -DNOSP_BUILD_BENCHMARKS=OFF.
# tools/ is outside the NOSP_CORE_SOURCES glob, so this entry point can never
# trip the entry-point guard above (same rationale as nosp_benchmark).
add_executable(nosp_view_depth_ab
    tools/bench/view_depth_ab.cpp
)
target_link_libraries(nosp_view_depth_ab PRIVATE nosp_core)
target_include_directories(nosp_view_depth_ab PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)
target_include_directories(nosp_view_depth_ab SYSTEM PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/external
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Indexicon-Spatial-Library-main/indexes
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/single_include
)
target_include_directories(nosp_view_depth_ab SYSTEM PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
    ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src
)
target_link_libraries(nosp_view_depth_ab PRIVATE raylib nosp_warnings)
if(NOSP_HAVE_ONNXRUNTIME)
    target_link_libraries(nosp_view_depth_ab PRIVATE onnxruntime)
    target_compile_definitions(nosp_view_depth_ab PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
endif()

# nosp_pred_eval's library sources: shared by the tool (build/bin, next to
# nosp_datagen) and by its test below.
set(_nosp_pred_eval_sources
    src/spatial/PredictionEvaluator.cpp
    src/spatial/HeadroomEvaluator.cpp
    src/spatial/HierarchicalDatasetExporter.cpp
    src/spatial/FamilyDatasetFile.cpp
    src/spatial/OptimalSliceEvaluator.cpp
    src/spatial/SplitFamily.cpp
    src/spatial/MeshSplitter.cpp
    src/spatial/SplitConstrainedBuilder.cpp
    src/spatial/TraversalKernel.cpp
    src/spatial/ViewAlignedSplitter.cpp
    src/spatial/DatasetProvenance.cpp
    src/camera/OrbitRig.cpp
    src/camera/OrbitTrajectory.cpp
    src/camera/ViewpointMetricProfiler.cpp
    ${NOSP_MESH_ASSET_SOURCES}
)

# -----------------------------------------------------------------------------
# Unit Tests
# -----------------------------------------------------------------------------
if(NOSP_BUILD_TESTS)
    set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests")
    set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/tests")
    set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/tests")

    enable_testing()

    # -----------------------------------------------------------------------------
    # No-allocation harness wiring contract (no-alloc-harness-odr-guard)
    # Each nosp_*_tests executable owns exactly one main(). The harness header
    # tests/NoAllocTestHarness.hpp is declarations-only and safe to include from
    # multiple translation units; its single definition TU
    # tests/NoAllocTestHarness.cpp (counters + replacement operators + helpers)
    # must be compiled into every test executable that includes the header,
    # exactly once. Omitting it fails at link time with unresolved externals
    # (loud) rather than silently disabling the zero-allocation gate. With the
    # NOSP_EXPECT_NO_ALLOC helper set as it stands today, the linker names at
    # least nosp::test::ResetAllocCounters(), nosp::test::CaptureAllocSnapshot()
    # and nosp::test::g_failureCount; helpers added to the macro later would show
    # up in that diagnostic too, as does any harness symbol the test calls itself
    # (a main() returning nosp::test::GetFailureCount() adds that name). The
    # two-TU regression target
    # nosp_noalloc_harness_tests proves multi-TU inclusion counts correctly.
    # -----------------------------------------------------------------------------

    add_executable(nosp_tests
        tests/camera/test_orbit_rig.cpp
        src/camera/OrbitRig.cpp
    )
    target_include_directories(nosp_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    # Math core references Raylib data types only, but link raylib for safety.
    target_link_libraries(nosp_tests PRIVATE raylib)

    add_test(NAME orbit_rig COMMAND nosp_tests)
    nosp_add_perf_test(orbit_rig nosp_tests)

    # orbit-generator-reconciliation `stage3-trajectory-mode`: ordered paths.
    add_executable(nosp_orbit_trajectory_tests
        tests/camera/test_orbit_trajectory.cpp
        src/camera/OrbitTrajectory.cpp
        src/camera/OrbitRig.cpp
    )
    target_include_directories(nosp_orbit_trajectory_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_orbit_trajectory_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_orbit_trajectory_tests PRIVATE raylib)
    add_test(NAME orbit_trajectory COMMAND nosp_orbit_trajectory_tests)

    # orbit-generator-reconciliation `stage2-one-quaternion`: one quaternion
    # implementation, goldens from the pre-refactor code, the measured
    # basis/legacy relation, and the roll-aliasing detector.
    add_executable(nosp_camera_quaternion_tests
        tests/camera/test_camera_quaternion.cpp
        src/camera/CameraPathScript.cpp
        src/camera/TrajectorySmoother.cpp
        src/camera/OrbitRig.cpp
    )
    target_include_directories(nosp_camera_quaternion_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_camera_quaternion_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_camera_quaternion_tests PRIVATE raylib)
    add_test(NAME camera_quaternion COMMAND nosp_camera_quaternion_tests)

    # Separate executable: each test file owns its own main().
    add_executable(nosp_serializer_tests
        tests/camera/test_pose_serializer.cpp
        src/camera/OrbitRig.cpp
        src/camera/PoseSerializer.cpp
    )
    target_include_directories(nosp_serializer_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_serializer_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_serializer_tests PRIVATE raylib)

    add_test(NAME pose_serializer COMMAND nosp_serializer_tests)
    nosp_add_perf_test(pose_serializer nosp_serializer_tests)

    # Separate executable: each test file owns its own main().
    add_executable(nosp_traversal_tests
        tests/spatial/test_traversal_kernel.cpp
        src/spatial/TraversalKernel.cpp
    )
    target_include_directories(nosp_traversal_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_traversal_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_traversal_tests PRIVATE raylib)

    add_test(NAME traversal_kernel COMMAND nosp_traversal_tests)

    # core-geometry-math Stage 1: nosp::math shared primitives (Geometry.hpp),
    # bit-exact against the originals they mirror (MeshSplitter, TraversalKernel).
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/math/test_geometry.cpp")
        add_executable(nosp_geometry_tests
            tests/math/test_geometry.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/TraversalKernel.cpp
        )
        target_include_directories(nosp_geometry_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_geometry_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_geometry_tests PRIVATE raylib)
        add_test(NAME geometry COMMAND nosp_geometry_tests)
    endif()

    # CRC-32 shared utility (nosp::math::Crc32, crc32-and-provenance-duplication):
    # known answers + bit-exact parity against the seven pre-migration CRC-32
    # implementations (verbatim copies in ref::).
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/math/test_crc32.cpp")
        add_executable(nosp_crc32_tests
            tests/math/test_crc32.cpp
        )
        target_include_directories(nosp_crc32_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_crc32_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_crc32_tests PRIVATE raylib)
        add_test(NAME crc32 COMMAND nosp_crc32_tests)
    endif()

    # core-geometry-math `covariance-3x3`: property tests (random, repeated
    # eigenvalues, coplanar / colinear / identical points, NaN termination) for
    # the shared symmetric 3x3 eigen-solver. Header-only, no raylib.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/math/test_symmetric_eigen3.cpp")
        add_executable(nosp_symmetric_eigen3_tests tests/math/test_symmetric_eigen3.cpp)
        target_include_directories(nosp_symmetric_eigen3_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        add_test(NAME symmetric_eigen3 COMMAND nosp_symmetric_eigen3_tests)
    endif()

    # Separate executable: each test file owns its own main().
    add_executable(nosp_compact_bvh_compressor_tests
        tests/spatial/test_compact_bvh_compressor.cpp
        tests/NoAllocTestHarness.cpp
        src/spatial/CompactBVHCompressor.cpp
    )
    target_include_directories(nosp_compact_bvh_compressor_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_compact_bvh_compressor_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_compact_bvh_compressor_tests PRIVATE raylib)
    add_test(NAME compact_bvh_compressor COMMAND nosp_compact_bvh_compressor_tests)

    # Separate executable: each test file owns its own main().
    add_executable(nosp_slicer_tests
        tests/spatial/test_mesh_splitter.cpp
        src/spatial/MeshSplitter.cpp
    )
    target_include_directories(nosp_slicer_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_slicer_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_slicer_tests PRIVATE raylib)

    add_test(NAME mesh_splitter COMMAND nosp_slicer_tests)

    # Separate executable: each test file owns its own main().
    add_executable(nosp_builder_tests
        tests/spatial/test_split_constrained_builder.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
    )
    target_include_directories(nosp_builder_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_builder_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_builder_tests PRIVATE raylib)

    add_test(NAME split_constrained_builder COMMAND nosp_builder_tests)

    # Separate executable: viewpoint metric profiler test suite.
    add_executable(nosp_profiler_tests
        tests/camera/test_viewpoint_metric_profiler.cpp
        tests/NoAllocTestHarness.cpp
        src/camera/ViewpointMetricProfiler.cpp
        src/spatial/TraversalKernel.cpp
    )
    target_include_directories(nosp_profiler_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_profiler_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_profiler_tests PRIVATE raylib)

    add_test(NAME viewpoint_metric_profiler COMMAND nosp_profiler_tests)
    nosp_add_perf_test(viewpoint_metric_profiler nosp_profiler_tests)

    # Optimal Slice Evaluator test suite
    add_executable(nosp_evaluator_tests
        tests/spatial/test_optimal_slice_evaluator.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/spatial/SplitFamily.cpp
        src/camera/OrbitRig.cpp
        ${NOSP_MESH_ASSET_SOURCES}
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/ViewpointMetricProfiler.cpp
    )
    target_include_directories(nosp_evaluator_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_evaluator_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_evaluator_tests PRIVATE raylib)
    add_test(NAME optimal_slice_evaluator COMMAND nosp_evaluator_tests)
    nosp_add_perf_test(optimal_slice_evaluator nosp_evaluator_tests)

    # mingw-thread-exit-heap-corruption: 20 rounds x 64 short-lived threads build
    # and score with their own arenas; results must equal the single-thread
    # reference (the builder / evaluator no longer keep thread_local vectors).
    add_executable(nosp_thread_exit_scratch_tests
        tests/spatial/test_thread_exit_scratch.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/spatial/SplitFamily.cpp
        src/camera/OrbitRig.cpp
        ${NOSP_MESH_ASSET_SOURCES}
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/ViewpointMetricProfiler.cpp
    )
    target_include_directories(nosp_thread_exit_scratch_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_thread_exit_scratch_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_thread_exit_scratch_tests PRIVATE raylib)
    add_test(NAME thread_exit_scratch COMMAND nosp_thread_exit_scratch_tests)

    # Split Family Registry test suite (plan_split_family_registry.md)
    add_executable(nosp_split_family_tests
        tests/spatial/test_split_family_registry.cpp
        src/spatial/SplitFamily.cpp
        src/spatial/FamilyDatasetFile.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/camera/OrbitRig.cpp
        ${NOSP_MESH_ASSET_SOURCES}
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/ViewpointMetricProfiler.cpp
    )
    target_include_directories(nosp_split_family_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_split_family_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_split_family_tests PRIVATE raylib)
    add_test(NAME split_family_registry COMMAND nosp_split_family_tests)

    # Families 2-4: camera_frame, free_oriented, pca (camera-frame-split-family,
    # free-oriented-split-family, pca-split-family).
    add_executable(nosp_split_families_ext_tests
        tests/spatial/test_split_families_ext.cpp
        src/spatial/SplitFamily.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/camera/OrbitRig.cpp
        ${NOSP_MESH_ASSET_SOURCES}
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/ViewpointMetricProfiler.cpp
    )
    target_include_directories(nosp_split_families_ext_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_split_families_ext_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_split_families_ext_tests PRIVATE raylib)
    add_test(NAME split_families_ext COMMAND nosp_split_families_ext_tests)

    # family-comparison-report: the compare library + the nosp_family_compare tool.
    add_executable(nosp_family_compare_tests
        tests/spatial/test_family_compare.cpp
        src/spatial/FamilyCompare.cpp
        src/spatial/FamilyDatasetFile.cpp
    )
    target_include_directories(nosp_family_compare_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_family_compare_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_family_compare_tests PRIVATE raylib)
    add_test(NAME family_compare COMMAND nosp_family_compare_tests)

    # measured-prediction-evaluator (root mode): the test of nosp_pred_eval's
    # library (the tool itself is built with nosp_datagen, into build/bin).
    add_executable(nosp_pred_eval_tests
        tests/spatial/test_prediction_evaluator.cpp
        src/spatial/BatchDataCollector.cpp
        src/spatial/HierarchicalLabeler.cpp
        src/spatial/SideBudgetEvaluator.cpp
        src/spatial/SidedSplitBuilder.cpp
        ${_nosp_pred_eval_sources}
    )
    target_include_directories(nosp_pred_eval_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_pred_eval_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_pred_eval_tests PRIVATE raylib)
    add_test(NAME prediction_evaluator COMMAND nosp_pred_eval_tests)

    # runtime-inference-replay-runner: the replay loop with a fake predictor.
    add_executable(nosp_runtime_replay_tests tests/neural/test_runtime_replay.cpp)
    target_link_libraries(nosp_runtime_replay_tests PRIVATE nosp_core)
    target_include_directories(nosp_runtime_replay_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_runtime_replay_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Indexicon-Spatial-Library-main/indexes
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/single_include
        ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src)
    target_link_libraries(nosp_runtime_replay_tests PRIVATE raylib)
    if(NOSP_HAVE_ONNXRUNTIME)
        target_link_libraries(nosp_runtime_replay_tests PRIVATE onnxruntime)
        target_compile_definitions(nosp_runtime_replay_tests PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
    endif()
    add_test(NAME runtime_replay COMMAND nosp_runtime_replay_tests)
    set_tests_properties(runtime_replay PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

    # collection-flow-viewer: the dataset verifier (shared per-pose evaluation).
    add_executable(nosp_dataset_verifier_tests
        tests/spatial/test_dataset_verifier.cpp
        src/spatial/DatasetVerifier.cpp
        src/spatial/BatchDataCollector.cpp
        ${_nosp_pred_eval_sources}
    )
    target_include_directories(nosp_dataset_verifier_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_dataset_verifier_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_dataset_verifier_tests PRIVATE raylib)
    add_test(NAME dataset_verifier COMMAND nosp_dataset_verifier_tests)
    set_tests_properties(dataset_verifier PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

    # view-depth-camera-to-object-slide: the dense CameraToFar mode of family 1.
    add_executable(nosp_view_depth_slide_tests
        tests/spatial/test_view_depth_slide.cpp
        src/spatial/BatchDataCollector.cpp
        src/spatial/ViewDepthSlideProfile.cpp
        ${_nosp_pred_eval_sources}
    )
    target_include_directories(nosp_view_depth_slide_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_view_depth_slide_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_view_depth_slide_tests PRIVATE raylib)
    add_test(NAME view_depth_slide COMMAND nosp_view_depth_slide_tests)

    # free-oriented-split-family angle-diagnostics: best-normal angle histograms.
    add_executable(nosp_family_angle_report_tests
        tests/spatial/test_family_angle_report.cpp
        src/spatial/FamilyAngleReport.cpp
        src/spatial/BatchDataCollector.cpp
        ${_nosp_pred_eval_sources}
    )
    target_include_directories(nosp_family_angle_report_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_family_angle_report_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_family_angle_report_tests PRIVATE raylib)
    add_test(NAME family_angle_report COMMAND nosp_family_angle_report_tests)
    set_tests_properties(family_angle_report PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

    # family-comparison-report: guard assertion + per-level hierarchical wins.
    add_executable(nosp_family_compare_checks_tests
        tests/spatial/test_family_compare_checks.cpp
        src/spatial/FamilyCompareChecks.cpp
        src/spatial/HierarchicalLabeler.cpp
        src/spatial/BatchDataCollector.cpp
        ${_nosp_pred_eval_sources}
    )
    target_include_directories(nosp_family_compare_checks_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_family_compare_checks_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_family_compare_checks_tests PRIVATE raylib)
    add_test(NAME family_compare_checks COMMAND nosp_family_compare_checks_tests)

    # collection-flow-viewer `viewer-model`.
    add_executable(nosp_collection_viewer_tests
        tests/spatial/test_collection_viewer.cpp
        src/spatial/CollectionViewer.cpp
        src/spatial/HierarchicalLabeler.cpp
        src/spatial/DatasetVerifier.cpp
        src/spatial/BatchDataCollector.cpp
        ${_nosp_pred_eval_sources}
    )
    target_include_directories(nosp_collection_viewer_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_collection_viewer_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_collection_viewer_tests PRIVATE raylib)
    add_test(NAME collection_viewer COMMAND nosp_collection_viewer_tests)
    set_tests_properties(collection_viewer PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(family_compare_checks PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(view_depth_slide PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    set_tests_properties(prediction_evaluator PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

    # -----------------------------------------------------------------------------
    # Partitioner-gradient / per-view structure selection suite
    # (plan_per_view_structure_selection.md, plan_partitioner_gradient.md,
    #  plan_partitioner_gradient_whole_view.md)
    #
    # Guarded on the shared sources existing so a partially landed checkout still
    # configures. NOSP_COUNTED_SOURCES is the one counted kernel path every
    # target below measures with: the counted tree, the counted frustum query,
    # the exporters, the SAH builder that produces the label baseline FlatBVH,
    # and the ONE shared frustum extractor.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/StructureExporters.cpp")
        set(NOSP_COUNTED_SOURCES
            src/spatial/TraversalKernel.cpp
            src/spatial/CountedTree.cpp
            src/spatial/CountedFrustumQuery.cpp
            src/spatial/StructureExporters.cpp
            src/spatial/GridDdaTraversal.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/BruteForceIndex.cpp
            src/spatial/PCAOrientedIndex.cpp
            src/spatial/PartitionConfigSchema.cpp
            src/render/FrustumExtractor.cpp
            ${NOSP_MESH_ASSET_SOURCES}
        )

        # per-view-structure-selection: vendored exporters, the counted grid
        # DDA and the .nospstruct sidecar. Each vendored test links only its own
        # adapter (the export is defined in the adapter's .cpp).
        set(NOSP_STRUCT_VENDOR_INCLUDES
            ${CMAKE_CURRENT_SOURCE_DIR}/external
            ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src
            ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/Indexicon-Spatial-Library-main/indexes
        )
        foreach(_nosp_struct_test IN ITEMS
                "export_tinybvh|src/spatial/TinyBVHIndex.cpp;src/spatial/TinyBVHImpl.cpp"
                "export_bvh_index|src/spatial/BVHIndex.cpp"
                "export_rtree|src/spatial/IndexiconAdapters.cpp"
                "grid_dda|src/spatial/UniformGridIndex.cpp"
                "structure_dataset_file|src/spatial/StructureDatasetFile.cpp;src/spatial/StructureSelector.cpp")
            string(REPLACE "|" ";" _nosp_struct_parts "${_nosp_struct_test}")
            list(GET _nosp_struct_parts 0 _nosp_struct_name)
            list(REMOVE_AT _nosp_struct_parts 0)
            if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_${_nosp_struct_name}.cpp")
                add_executable(nosp_${_nosp_struct_name}_tests
                    tests/spatial/test_${_nosp_struct_name}.cpp
                    tests/NoAllocTestHarness.cpp
                    ${NOSP_COUNTED_SOURCES}
                    ${_nosp_struct_parts}
                )
                target_include_directories(nosp_${_nosp_struct_name}_tests PRIVATE
                    ${CMAKE_CURRENT_SOURCE_DIR}/include
                )
                target_include_directories(nosp_${_nosp_struct_name}_tests SYSTEM PRIVATE
                    ${NOSP_STRUCT_VENDOR_INCLUDES}
                )
                target_link_libraries(nosp_${_nosp_struct_name}_tests PRIVATE raylib)
                add_test(NAME ${_nosp_struct_name} COMMAND nosp_${_nosp_struct_name}_tests)
                set_tests_properties(${_nosp_struct_name} PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
            endif()
        endforeach()

        # Every counted-kernel test links the no-allocation harness: the zero
        # allocation rule binds the per-pose trace, the per-frustum query and
        # the layout dispatch, not only the existing index backends.
        add_executable(nosp_counted_tree_tests
            tests/spatial/test_counted_tree.cpp
            tests/NoAllocTestHarness.cpp
            ${NOSP_COUNTED_SOURCES}
        )
        target_include_directories(nosp_counted_tree_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_counted_tree_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_counted_tree_tests PRIVATE raylib)
        add_test(NAME counted_tree COMMAND nosp_counted_tree_tests)

        add_executable(nosp_counted_frustum_query_tests
            tests/spatial/test_counted_frustum_query.cpp
            tests/NoAllocTestHarness.cpp
            ${NOSP_COUNTED_SOURCES}
        )
        target_include_directories(nosp_counted_frustum_query_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_counted_frustum_query_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_counted_frustum_query_tests PRIVATE raylib)
        add_test(NAME counted_frustum_query COMMAND nosp_counted_frustum_query_tests)
    endif()

    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/StructureSelector.cpp")
        add_executable(nosp_structure_selector_tests
            tests/spatial/test_structure_selector.cpp
            tests/NoAllocTestHarness.cpp
            ${NOSP_COUNTED_SOURCES}
            src/spatial/StructureSelector.cpp
        )
        target_include_directories(nosp_structure_selector_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_structure_selector_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_structure_selector_tests PRIVATE raylib)
        add_test(NAME structure_selector COMMAND nosp_structure_selector_tests)
    endif()

    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/StructureSelector.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/PartitionerBucket.cpp")
        # Variant A's own gate suite (plan_partitioner_gradient_whole_view.md
        # Stage 3): trivial layout, bit-parity with StructureSelector, culling
        # parity with a plain QueryCountedTree, and the separability control.
        add_executable(nosp_layout_whole_view_tests
            tests/spatial/test_layout_whole_view.cpp
            tests/NoAllocTestHarness.cpp
            ${NOSP_COUNTED_SOURCES}
            src/spatial/StructureSelector.cpp
            src/spatial/PartitionerBucket.cpp
            src/spatial/PartitionerGradientLabeler.cpp
            src/spatial/GradientCellLayout.cpp
            src/camera/OrbitRig.cpp
        )
        target_include_directories(nosp_layout_whole_view_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_layout_whole_view_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_layout_whole_view_tests PRIVATE raylib)
        add_test(NAME layout_whole_view COMMAND nosp_layout_whole_view_tests)
    endif()

    # Variant B of partitioner-gradient (plan_partitioner_gradient_mesh_chunks.md)
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_mesh_chunk_layout.cpp")
        add_executable(nosp_mesh_chunk_layout_tests
            tests/spatial/test_mesh_chunk_layout.cpp
            tests/NoAllocTestHarness.cpp
            src/spatial/MeshChunkLayout.cpp
            src/spatial/GradientCellLayout.cpp
            src/spatial/CountedTree.cpp
            src/spatial/CountedFrustumQuery.cpp
            src/spatial/TraversalKernel.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/BruteForceIndex.cpp
            src/spatial/PartitionConfigSchema.cpp
            ${NOSP_MESH_ASSET_SOURCES}
            src/render/FrustumExtractor.cpp
            src/camera/OrbitRig.cpp
        )
        target_include_directories(nosp_mesh_chunk_layout_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
            ${CMAKE_CURRENT_SOURCE_DIR}/tests
        )
        target_include_directories(nosp_mesh_chunk_layout_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
            ${CMAKE_CURRENT_SOURCE_DIR}/external/raylib/src
        )
        target_link_libraries(nosp_mesh_chunk_layout_tests PRIVATE raylib)
        add_test(NAME mesh_chunk_layout COMMAND nosp_mesh_chunk_layout_tests)
    endif()

    # Variant C of partitioner-gradient (plan_partitioner_gradient_frustum_cells.md
    # Stage 3): screen tile x view-depth slice cells over one shared bucket.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_frustum_cell_layout.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/PartitionerBucket.cpp"
       AND DEFINED NOSP_COUNTED_SOURCES)
        add_executable(nosp_frustum_cell_layout_tests
            tests/spatial/test_frustum_cell_layout.cpp
            tests/NoAllocTestHarness.cpp
            ${NOSP_COUNTED_SOURCES}
            src/spatial/FrustumCellLayout.cpp
            src/spatial/GradientCellLayout.cpp
            src/spatial/PartitionerBucket.cpp
            src/spatial/PartitionerGradientLabeler.cpp
            src/camera/OrbitRig.cpp
        )
        target_include_directories(nosp_frustum_cell_layout_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
            ${CMAKE_CURRENT_SOURCE_DIR}/tests
        )
        target_include_directories(nosp_frustum_cell_layout_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
            ${CMAKE_CURRENT_SOURCE_DIR}/external/raylib/src
        )
        target_link_libraries(nosp_frustum_cell_layout_tests PRIVATE raylib)
        add_test(NAME frustum_cell_layout COMMAND nosp_frustum_cell_layout_tests)
    endif()

    # Plane validity radius (plan .ignore/implementation/plan_plane_validity_radius_heatmap.md)
    # -----------------------------------------------------------------------------
    add_executable(nosp_neighborhood_sampler_tests
        tests/camera/test_neighborhood_sampler.cpp
        src/camera/NeighborhoodSampler.cpp
    )
    target_include_directories(nosp_neighborhood_sampler_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_link_libraries(nosp_neighborhood_sampler_tests PRIVATE raylib)
    add_test(NAME neighborhood_sampler COMMAND nosp_neighborhood_sampler_tests)

    add_executable(nosp_plane_retention_probe_tests
        tests/spatial/test_plane_retention_probe.cpp
        tests/NoAllocTestHarness.cpp
        src/spatial/PlaneRetentionProbe.cpp
        src/spatial/SplitFamily.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/camera/NeighborhoodSampler.cpp
        src/camera/OrbitRig.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/ViewpointMetricProfiler.cpp
    )
    target_include_directories(nosp_plane_retention_probe_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_plane_retention_probe_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_plane_retention_probe_tests PRIVATE raylib)
    add_test(NAME plane_retention_probe COMMAND nosp_plane_retention_probe_tests)

    # Onion operational inference layer, Phase 0 (plan
    # .ignore/implementation/plan_onion_operational_inference_layer.md): scripted pose paths.
    add_executable(nosp_camera_path_script_tests
        tests/camera/test_camera_path_script.cpp
        tests/NoAllocTestHarness.cpp
        src/camera/CameraPathScript.cpp
        src/camera/OrbitRig.cpp
    )
    target_include_directories(nosp_camera_path_script_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_camera_path_script_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_camera_path_script_tests PRIVATE raylib)
    add_test(NAME camera_path_script COMMAND nosp_camera_path_script_tests)

    add_executable(nosp_validity_radius_map_tests
        tests/neural/test_validity_radius_map.cpp
        tests/NoAllocTestHarness.cpp
        src/neural/ValidityRadiusMap.cpp
    )
    target_include_directories(nosp_validity_radius_map_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_validity_radius_map_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_validity_radius_map_tests PRIVATE raylib)
    add_test(NAME validity_radius_map COMMAND nosp_validity_radius_map_tests)

    # knn-confidence-gate (idea 29): shared pose kNN index + the confidence gate.
    add_executable(nosp_pose_knn_index_tests
        tests/neural/test_pose_knn_index.cpp
        tests/NoAllocTestHarness.cpp
        src/neural/PoseKnnIndex.cpp
    )
    target_include_directories(nosp_pose_knn_index_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_pose_knn_index_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_pose_knn_index_tests PRIVATE raylib)
    add_test(NAME pose_knn_index COMMAND nosp_pose_knn_index_tests)

    add_executable(nosp_knn_confidence_gate_tests
        tests/neural/test_knn_confidence_gate.cpp
        tests/NoAllocTestHarness.cpp
        src/neural/KnnConfidenceGate.cpp
        src/neural/PoseKnnIndex.cpp
        src/spatial/PlaneRetentionProbe.cpp
        src/spatial/SplitFamily.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/camera/NeighborhoodSampler.cpp
        src/camera/OrbitRig.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/ViewpointMetricProfiler.cpp
    )
    target_include_directories(nosp_knn_confidence_gate_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_knn_confidence_gate_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_knn_confidence_gate_tests PRIVATE raylib)
    add_test(NAME knn_confidence_gate COMMAND nosp_knn_confidence_gate_tests)

    # gaussian-splat-view-culling (NOSP-GS, playground idea 33): splat cloud,
    # CPU reference rasterizer, oracle cutoff and INRIA .ply loader. RUN_SERIAL
    # because the suites use the global alloc harness / long renders.
    set(_nosp_splat_core_sources
        src/render/SplatCloud.cpp
        src/render/SplatRasterizerRef.cpp
        src/render/FrustumExtractor.cpp
        ${NOSP_MESH_ASSET_SOURCES}
    )
    set(_nosp_splat_test_cloud tests/render/test_splat_cloud.cpp)
    set(_nosp_splat_test_rasterizer tests/render/test_splat_rasterizer_ref.cpp
        tests/NoAllocTestHarness.cpp src/spatial/BruteForceIndex.cpp)
    set(_nosp_splat_test_oracle tests/spatial/test_splat_cutoff_oracle.cpp
        src/spatial/SplatCutoffOracle.cpp src/spatial/ViewAlignedSplitter.cpp
        src/spatial/MeshSplitter.cpp src/camera/OrbitRig.cpp)
    set(_nosp_splat_test_ply tests/render/test_splat_ply.cpp src/render/SplatPly.cpp)
    foreach(_nosp_splat_t IN ITEMS cloud rasterizer oracle ply)
        add_executable(nosp_splat_${_nosp_splat_t}_tests
            ${_nosp_splat_test_${_nosp_splat_t}} ${_nosp_splat_core_sources})
        target_include_directories(nosp_splat_${_nosp_splat_t}_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_splat_${_nosp_splat_t}_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_splat_${_nosp_splat_t}_tests PRIVATE raylib)
        add_test(NAME splat_${_nosp_splat_t} COMMAND nosp_splat_${_nosp_splat_t}_tests)
        set_tests_properties(splat_${_nosp_splat_t} PROPERTIES RUN_SERIAL TRUE)
    endforeach()

    # knn-warm-start-split-search (idea 28): candidate windows + masked evaluator.
    add_executable(nosp_candidate_window_tests
        tests/spatial/test_candidate_window.cpp
        tests/NoAllocTestHarness.cpp
        src/spatial/CandidateWindow.cpp
    )
    target_include_directories(nosp_candidate_window_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_candidate_window_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_candidate_window_tests PRIVATE raylib)
    add_test(NAME candidate_window COMMAND nosp_candidate_window_tests)

    add_executable(nosp_masked_slice_evaluator_tests
        tests/spatial/test_masked_slice_evaluator.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/spatial/SplitFamily.cpp
        src/camera/OrbitRig.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/ViewpointMetricProfiler.cpp
    )
    target_include_directories(nosp_masked_slice_evaluator_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_masked_slice_evaluator_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_masked_slice_evaluator_tests PRIVATE raylib)
    add_test(NAME masked_slice_evaluator COMMAND nosp_masked_slice_evaluator_tests)

    # onion-knn-prototype-solver (idea 32): plane-bin codec, lossless outcome
    # condenser and the prototype solver (.nospknn + Lookup).
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_plane_bin_codec.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/PlaneBinCodec.cpp")
        add_executable(nosp_plane_bin_codec_tests
            tests/spatial/test_plane_bin_codec.cpp
            tests/NoAllocTestHarness.cpp
            src/spatial/PlaneBinCodec.cpp
            src/spatial/SplitFamily.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/OptimalSliceEvaluator.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/TraversalKernel.cpp
            src/spatial/ViewAlignedSplitter.cpp
            src/camera/OrbitRig.cpp
            src/camera/ViewpointMetricProfiler.cpp
        )
        target_include_directories(nosp_plane_bin_codec_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_plane_bin_codec_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_plane_bin_codec_tests PRIVATE raylib)
        add_test(NAME plane_bin_codec COMMAND nosp_plane_bin_codec_tests)
    endif()

    set(_nosp_knn_proto_test_sources
        tests/NoAllocTestHarness.cpp
        src/neural/KnnConfidenceGate.cpp
        src/neural/PoseKnnIndex.cpp
        src/spatial/PlaneRetentionProbe.cpp
        src/spatial/SplitFamily.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/camera/NeighborhoodSampler.cpp
        src/camera/OrbitRig.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/ViewpointMetricProfiler.cpp
    )
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_outcome_condenser.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/OutcomeCondenser.cpp")
        add_executable(nosp_outcome_condenser_tests
            tests/spatial/test_outcome_condenser.cpp
            src/spatial/OutcomeCondenser.cpp
            ${_nosp_knn_proto_test_sources}
        )
        target_include_directories(nosp_outcome_condenser_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_outcome_condenser_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_outcome_condenser_tests PRIVATE raylib)
        add_test(NAME outcome_condenser COMMAND nosp_outcome_condenser_tests)
    endif()
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_knn_prototype_solver.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/neural/KnnPrototypeSolver.cpp")
        add_executable(nosp_knn_prototype_solver_tests
            tests/neural/test_knn_prototype_solver.cpp
            src/neural/KnnPrototypeSolver.cpp
            ${_nosp_knn_proto_test_sources}
        )
        target_include_directories(nosp_knn_prototype_solver_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_knn_prototype_solver_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_knn_prototype_solver_tests PRIVATE raylib)
        add_test(NAME knn_prototype_solver COMMAND nosp_knn_prototype_solver_tests)
    endif()


    # -----------------------------------------------------------------------------
    # Hierarchical labeler test suite (hierarchical-split-recursion, plan
    # .ignore/implementation/plan_hierarchical_split_recursion.md stage 6)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_hierarchical_labeler.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/render/MeshAsset.cpp")
        add_executable(nosp_hierarchical_label_tests
            tests/spatial/test_hierarchical_labeler.cpp
            src/render/MeshAsset.cpp
            src/spatial/HierarchicalLabeler.cpp
            src/spatial/SplitFamily.cpp
            src/spatial/OptimalSliceEvaluator.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/TraversalKernel.cpp
            src/spatial/ViewAlignedSplitter.cpp
            src/camera/ViewpointMetricProfiler.cpp
        )
        target_include_directories(nosp_hierarchical_label_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_hierarchical_label_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_hierarchical_label_tests PRIVATE raylib)
        add_test(NAME hierarchical_labeler COMMAND nosp_hierarchical_label_tests)
    endif()

    # Hierarchical dataset exporter test suite (sub-task
    # `hierarchical-dataset-exporter`; header-only dependency on
    # HierarchicalLabeler.hpp — the exporter test hand-builds its trees).
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_hierarchical_dataset_exporter.cpp")
        add_executable(nosp_hier_export_tests
            tests/spatial/test_hierarchical_dataset_exporter.cpp
            src/spatial/HierarchicalDatasetExporter.cpp
        )
        target_include_directories(nosp_hier_export_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_hier_export_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_hier_export_tests PRIVATE raylib)
        add_test(NAME hierarchical_dataset_exporter COMMAND nosp_hier_export_tests)
    endif()

    # Partition Config Schema test suite
    add_executable(nosp_partition_config_tests
        tests/spatial/test_partition_config_schema.cpp
        src/spatial/PartitionConfigSchema.cpp
    )
    target_include_directories(nosp_partition_config_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_partition_config_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_partition_config_tests PRIVATE raylib)
    add_test(NAME partition_config_schema COMMAND nosp_partition_config_tests)

    # Dataset Schema Contract test suite
    add_executable(nosp_dataset_schema_tests
        tests/spatial/test_dataset_schema.cpp
    )
    target_include_directories(nosp_dataset_schema_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_dataset_schema_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_dataset_schema_tests PRIVATE raylib)
    add_test(NAME dataset_schema_contract COMMAND nosp_dataset_schema_tests)

    # Pose Tensor Encoder test suite
    add_executable(nosp_tensor_encoder_tests
        tests/neural/test_pose_tensor_encoder.cpp
        src/neural/PoseTensorEncoder.cpp
    )
    target_include_directories(nosp_tensor_encoder_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_tensor_encoder_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_tensor_encoder_tests PRIVATE raylib)
    add_test(NAME pose_tensor_encoder COMMAND nosp_tensor_encoder_tests)

    # View-Conditioned Parameter Predictor test suite
    add_executable(nosp_view_parameter_predictor_tests
        tests/neural/test_view_parameter_predictor.cpp
        tests/NoAllocTestHarness.cpp
        src/neural/ViewParameterPredictor.cpp
    )
    target_include_directories(nosp_view_parameter_predictor_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_view_parameter_predictor_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
        ${CMAKE_CURRENT_SOURCE_DIR}/external/onnxruntime/include
    )
    target_link_libraries(nosp_view_parameter_predictor_tests PRIVATE raylib)
    if(NOSP_HAVE_ONNXRUNTIME)
        target_link_libraries(nosp_view_parameter_predictor_tests PRIVATE onnxruntime)
        target_compile_definitions(nosp_view_parameter_predictor_tests PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
    endif()
    add_test(NAME view_parameter_predictor COMMAND nosp_view_parameter_predictor_tests)
    nosp_add_perf_test(view_parameter_predictor nosp_view_parameter_predictor_tests)
    nosp_register_onnx_test(view_parameter_predictor nosp_view_parameter_predictor_tests)

    # Telemetry Overlay HUD test suite
    add_executable(nosp_telemetry_hud_tests
        tests/render/test_telemetry_overlay_hud.cpp
        src/render/TelemetryOverlayHUD.cpp
    )
    target_include_directories(nosp_telemetry_hud_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_telemetry_hud_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_telemetry_hud_tests PRIVATE raylib)
    add_test(NAME telemetry_overlay_hud COMMAND nosp_telemetry_hud_tests)

    # Partition Gizmo (3D bounding boxes / hierarchy tiers / axes / split planes)
    add_executable(nosp_partition_gizmo_tests
        tests/render/test_partition_gizmo.cpp
        src/render/PartitionGizmo.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/spatial/MeshSplitter.cpp
    )
    target_include_directories(nosp_partition_gizmo_tests PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_partition_gizmo_tests SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_partition_gizmo_tests PRIVATE raylib)
    add_test(NAME partition_gizmo COMMAND nosp_partition_gizmo_tests)

    # -----------------------------------------------------------------------------
    # View-aligned depth slicing test suite (view-aligned-depth-slicing)
    # Pure geometry over Triangle/SplitPlane plus the reused MeshSplitter
    # partition and bounding routines, with BruteForceIndex linked so the
    # visible-set parity check has a real oracle. Needs no windowing or GPU.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_view_aligned_splitter.cpp")
        add_executable(nosp_view_depth_tests
            tests/spatial/test_view_aligned_splitter.cpp
            tests/NoAllocTestHarness.cpp
            src/spatial/ViewAlignedSplitter.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/TraversalKernel.cpp
            src/spatial/BruteForceIndex.cpp
        )
        target_include_directories(nosp_view_depth_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_view_depth_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_view_depth_tests PRIVATE raylib)
        add_test(NAME view_aligned_depth_slicing COMMAND nosp_view_depth_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Headless view-depth A/B smoke (view-depth-headless-ab-benchmark)
    # Tiny run of nosp_view_depth_ab: exits 0 only when the set-exact parity
    # and determinism HTP checks held AND a valid per-call CSV was written to
    # the build dir. Deliberately independent of NOSP_BUILD_BENCHMARKS -- the
    # harness is plain std::chrono, no google/benchmark dependency.
    # -----------------------------------------------------------------------------
    add_test(NAME view_depth_ab_smoke
        COMMAND $<TARGET_FILE:nosp_view_depth_ab>
                --repeats 2
                --poses 16
                --out "${CMAKE_BINARY_DIR}/view_depth_ab_smoke.csv"
    )

    # -----------------------------------------------------------------------------
    # Mesh asset pipeline (mesh-asset-pipeline): extension-agnostic OBJ parsing,
    # CPU triangle-soup extraction, build-tree-safe asset resolution, scale-aware
    # epsilons and the move-only ModelHandle. Headless: never creates a window.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/test_mesh_asset.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/render/MeshAsset.cpp")
        add_executable(nosp_mesh_asset_tests
            tests/render/test_mesh_asset.cpp
            src/render/MeshAsset.cpp
        )
        target_include_directories(nosp_mesh_asset_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_mesh_asset_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_mesh_asset_tests PRIVATE raylib)
        add_test(NAME mesh_asset_pipeline COMMAND nosp_mesh_asset_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Real-mesh view-depth traversal headroom (measure-view-depth-traversal-headroom):
    # the >= 15% acceptance criterion of plan_view_aligned_depth_slicing section 4.3,
    # measured on the ACTUAL Stanford Bunny with the production builder and the
    # production traversal kernel -- one builder, one kernel, only the root split
    # plane differs between the depth family and the world-axis family.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_bunny_view_depth_headroom.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/render/MeshAsset.cpp")
        add_executable(nosp_bunny_headroom_tests
            tests/spatial/test_bunny_view_depth_headroom.cpp
            src/render/MeshAsset.cpp
            src/spatial/ViewAlignedSplitter.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/TraversalKernel.cpp
            src/spatial/BruteForceIndex.cpp
        )
        target_include_directories(nosp_bunny_headroom_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_bunny_headroom_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_bunny_headroom_tests PRIVATE raylib)
        add_test(NAME bunny_view_depth_headroom COMMAND nosp_bunny_headroom_tests)
        # Rewrites the CSV that view_depth_report_drift_lint reads.
        set_tests_properties(bunny_view_depth_headroom PROPERTIES RESOURCE_LOCK view_depth_evidence)
    endif()

    # -----------------------------------------------------------------------------
    # Binned SAH split evaluator (Task 22). The bin sweep is pure maths over
    # caller-owned scratch, so this suite asserts optimality against an exact
    # O(N log N) reference sweep rather than against a golden file.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_binned_sah_splitter.cpp")
        add_executable(nosp_binned_sah_tests
            tests/spatial/test_binned_sah_splitter.cpp
            src/spatial/BinnedSAHSplitter.cpp
        )
        target_include_directories(nosp_binned_sah_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_binned_sah_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_binned_sah_tests PRIVATE raylib)
        add_test(NAME binned_sah_splitter COMMAND nosp_binned_sah_tests)
    endif()

    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_indexicon_adapters.cpp")
        add_executable(nosp_indexicon_tests
            tests/spatial/test_indexicon_adapters.cpp
            src/spatial/IndexiconAdapters.cpp
            src/spatial/BruteForceIndex.cpp
        )
        target_include_directories(nosp_indexicon_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_indexicon_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
            ${CMAKE_CURRENT_SOURCE_DIR}/external/Indexicon-Spatial-Library-main/indexes
        )
        target_link_libraries(nosp_indexicon_tests PRIVATE raylib)
        add_test(NAME indexicon_adapters COMMAND nosp_indexicon_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Catmull-Rom trajectory smoother (Task 24). Pure-math core: no Raylib
    # windowing calls, so the whole sampler is testable headlessly.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/camera/test_trajectory_smoother.cpp")
        add_executable(nosp_trajectory_smoother_tests
            tests/camera/test_trajectory_smoother.cpp
            src/camera/TrajectorySmoother.cpp
            src/camera/OrbitRig.cpp
        )
        target_include_directories(nosp_trajectory_smoother_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_trajectory_smoother_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_trajectory_smoother_tests PRIVATE raylib)
        add_test(NAME trajectory_smoother COMMAND nosp_trajectory_smoother_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Two-TU regression test for the no-allocation harness (no-alloc-harness-odr-guard).
    # Both TUs include tests/NoAllocTestHarness.hpp and the target links the single
    # definition TU tests/NoAllocTestHarness.cpp exactly once: together they prove
    # that multi-TU inclusion links cleanly and both TUs observe one shared
    # allocation counter (forgetting tests/NoAllocTestHarness.cpp fails at link
    # time with unresolved externals naming nosp::test::ResetAllocCounters(),
    # nosp::test::CaptureAllocSnapshot(), nosp::test::g_failureCount and, because
    # this test's own main() calls it, nosp::test::GetFailureCount()).
    # Needs only the harness -- no raylib, no other modules.
    # -----------------------------------------------------------------------------
    add_executable(nosp_noalloc_harness_tests
        tests/test_noalloc_harness_multitu.cpp
        tests/test_noalloc_harness_multitu_helper.cpp
        tests/NoAllocTestHarness.cpp
    )
    add_test(NAME noalloc_harness_multi_tu COMMAND nosp_noalloc_harness_tests)
endif()

# -----------------------------------------------------------------------------
# Interactive Demos & Examples
# -----------------------------------------------------------------------------
# Every target below is declared through nosp_add_example() (plan_examples_
# category_folders.md stage 2 item 1), so its category, output folder, smoke test
# and manifest row come from one place. Sources, INCLUDE_DIRS and
# SYSTEM_INCLUDE_DIRS are byte-for-byte what each add_executable() had before;
# LIBS is omitted everywhere because every one of these demos linked exactly
# raylib (+ winmm on Windows), which is the helper's documented default.
# -----------------------------------------------------------------------------
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/examples")
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/examples")
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/examples")

# Orbit Rig Debug Demo (own main(); excluded from NOSP_CORE_SOURCES above)
# TITLE/SUMMARY/KEYS are the text of the dashboard.html card this target already
# had; they move here so the category, the folder, the smoke test and the card
# are all declared once (plan_examples_category_folders.md section 2, rule 1).
nosp_add_example(nosp_orbit_demo
    CATEGORY "Camera & Rig"
    TITLE "Camera Orbit Rig & Pose Sampler"
    SUMMARY "3D orbital camera rig visualizer rendering generated viewpoints on spherical shells around the Stanford Bunny. Displays camera pose markers, orientation lines to the target centroid, and active camera frustum viewing edges."
    KEYS "LEFT/RIGHT or N/P Cycle Pose, R Auto/Manual Radius, T Layout (scatter/great circle/helix), Mouse Drag Orbit, Mouse Wheel Zoom"
    LIBS nosp_example_framework raylib
    SOURCES
        src/camera/OrbitRigDemo.cpp
        src/camera/OrbitRig.cpp
        src/camera/OrbitTrajectory.cpp
)

# -----------------------------------------------------------------------------
# Evaluator Interactive Demo (own main(); Demo glob filter keeps it out of nosp_app)
# plan_nosp_evaluator_demo.md
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/OptimalSliceEvaluatorDemo.cpp")
    nosp_add_example(nosp_evaluator_demo
        CATEGORY "Spatial Indexing"
        TITLE "Optimal Slice Evaluator"
        SUMMARY "Interactive ground-truth slice optimizer making the SAH evaluation loop visible. Renders orbital camera poses, cached frustum ray grids, candidate split-plane quads cutting geometry, and live cost-curve sweeps across X/Y/Z axes."
        KEYS "LEFT/RIGHT Orbit Pose, 1/2/3 Select Axis X/Y/Z, ,/. Offset t, SPACE Jump to Best, TAB Ray Grid"
        LIBS nosp_example_framework raylib
        SOURCES
            src/spatial/OptimalSliceEvaluatorDemo.cpp
            src/spatial/SplitFamily.cpp
            src/spatial/OptimalSliceEvaluator.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/TraversalKernel.cpp
            src/spatial/ViewAlignedSplitter.cpp
            src/camera/OrbitRig.cpp
            src/camera/ViewpointMetricProfiler.cpp
    )
endif()

# -----------------------------------------------------------------------------
# Interactive demos for the remaining major stages (Runnable Interactive Demo
# Rule). Each owns its main() and is excluded from NOSP_CORE_SOURCES by the
# *Demo.cpp glob filter above.
# -----------------------------------------------------------------------------

# General quick-look mesh viewer: any catalog mesh (external/3d, assets/models)
# or OBJ path via --mesh, loaded through the shared MeshAsset CPU loader.
if(NOSP_MESH_ASSET_SOURCES)
    nosp_add_example(nosp_mesh_viewer
        CATEGORY "Render Engine"
        TITLE "Mesh Viewer"
        SUMMARY "General quick-look viewer for any repository mesh. Loads external/3d and assets/models geometry through the shared MeshAsset CPU loader (extension-agnostic, so *.obj.txt works), with flat shading baked from face normals and no synthetic fallback: an unloadable mesh is an error."
        KEYS "Mouse Drag Orbit, Mouse Wheel Zoom, N/P Next/Previous Mesh, W Wireframe, B Bounding Box, SPACE Pause, ESC Quit"
        SOURCES
            src/render/MeshViewerDemo.cpp
            ${NOSP_MESH_ASSET_SOURCES}
    )
endif()

# NOSP-GS (gaussian-splat-view-culling, playground idea 33): offline oracle
# dataset generator / evaluator, and the interactive splat viewer.
if(NOSP_MESH_ASSET_SOURCES)
    set(_nosp_splat_app_sources
        src/spatial/SplatCutoffOracle.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/spatial/MeshSplitter.cpp
        src/render/SplatCloud.cpp
        src/render/SplatRasterizerRef.cpp
        src/render/FrustumExtractor.cpp
        ${NOSP_MESH_ASSET_SOURCES}
    )
    add_executable(nosp_splat_datagen
        src/spatial/SplatDatagenMain.cpp
        src/spatial/DatasetProvenance.cpp
        src/camera/OrbitRig.cpp
        ${_nosp_splat_app_sources}
    )
    target_include_directories(nosp_splat_datagen PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_splat_datagen SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_splat_datagen PRIVATE raylib)
    # A tool, not an example: the playground flow finds it in bin/ like every other CLI.
    set_target_properties(nosp_splat_datagen PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

    nosp_add_example(nosp_splat_viewer_demo
        CATEGORY "Render Engine"
        TITLE "Gaussian Splat Viewer (EWA + depth cutoff)"
        SUMMARY "Stanford Bunny as Gaussian splats with a per-view depth cutoff (none / oracle / previous pose / predicted n/a), CPU back-to-front sort, premultiplied EWA quads and live PSNR against the unculled render at 128x128."
        KEYS "C Cutoff mode, G Cutoff gizmo, SPACE Pause rotation, Mouse Drag/Wheel Orbit, ESC Quit"
        SOURCES
            src/render/SplatViewerDemo.cpp
            ${_nosp_splat_app_sources}
    )
endif()

# Mesh Splitter & Geometry Classification (plan_mesh_slicing_engine.md)
nosp_add_example(nosp_slice_demo
    CATEGORY "Spatial Indexing"
    TITLE "Mesh Slicing & Polygon Clipping"
    SUMMARY "Interactive mesh splitter demonstrator. A movable cutting plane cuts a two-cluster triangle scene, coloring primitives by centroid side, calculating child AABBs and SAH surface areas, and running Sutherland-Hodgman polygon clipping on straddling triangles."
    KEYS "1/2/3 Select Split Axis X/Y/Z, ,/. Offset t in [0,1], TAB Toggle Straddler Clipping View"
    LIBS nosp_example_framework raylib
    SOURCES
        src/spatial/MeshSplitterDemo.cpp
        src/spatial/MeshSplitter.cpp
)

# Spatial Partition & Frustum Visualizer (plan_partition_gizmo_visualizer.md)
nosp_add_example(nosp_partition_gizmo_demo
    CATEGORY "Render Engine"
    TITLE "Spatial Partition 3D Gizmo"
    SUMMARY "Comprehensive 3D spatial partitioning visualizer rendering wireframe AABBs, oriented split planes, camera trajectory splines, and camera viewing frustum with live green (visible) vs red (culled) classification."
    KEYS "B Toggle Boxes, P Split Planes, F Frustum Wireframe, T Trajectory Spline, Mouse Orbit"
    LIBS nosp_example_framework raylib
    SOURCES
        src/render/PartitionGizmoDemo.cpp
        src/render/PartitionGizmoVisualizer.cpp
)
if(NOSP_BUILD_TESTS)
    # The fixture's nearest predicted viewpoint to the demo's default camera is view 12.
    add_test(NAME partition_gizmo_demo_samples
        COMMAND nosp_partition_gizmo_demo --smoke 5
                --samples ${CMAKE_CURRENT_SOURCE_DIR}/tests/render/fixtures/gizmo_samples.csv)
    set_tests_properties(partition_gizmo_demo_samples PROPERTIES
        LABELS "smoke;gui" TIMEOUT 60 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        PASS_REGULAR_EXPRESSION "GIZMO samples=3 view=12 best_axis=1 pred_axis=2")
    add_test(NAME partition_gizmo_demo_bad_samples
        COMMAND nosp_partition_gizmo_demo --smoke 5 --samples ${CMAKE_CURRENT_SOURCE_DIR}/CMakeLists.txt)
    set_tests_properties(partition_gizmo_demo_bad_samples PROPERTIES
        LABELS "smoke" TIMEOUT 60 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        PASS_REGULAR_EXPRESSION "bad --samples file")
endif()

# Neural Runtime & Dynamic Adaptation: the real Model 1 ONNX (--model), no stub
# (runtime-inference-replay-runner `demo-migration`).
nosp_add_example(nosp_neural_runtime_demo
    CATEGORY "Neural Runtime"
    TITLE "Neural Runtime & Dynamic Controller"
    SUMMARY "The real Model 1 ONNX (--model, no stub) through the runtime gating order every frame -- refit gate, prediction cache, inference, split stabilizer, rebuild -- against the SAH ground truth, with live counters. Without --model: the labelled SAH-only baseline."
    KEYS "LEFT/RIGHT Cycle Orbit Pose, Mouse Orbit, TAB Toggle Model1 vs BaselineSAH, ESC Clean Exit"
    LIBS nosp_example_framework raylib
    SOURCES
        src/neural/NeuralRuntimeDemo.cpp
        src/neural/RuntimeReplay.cpp
        src/neural/OnnxRuntimeBridge.cpp
        src/neural/DynamicPartitionController.cpp
        src/neural/PredictionCache.cpp
        src/neural/SplitStabilizer.cpp
        src/neural/PoseTensorEncoder.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/SplitFamily.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/OrbitRig.cpp
        src/camera/ViewpointMetricProfiler.cpp
)
if(NOSP_HAVE_ONNXRUNTIME)
    target_link_libraries(nosp_neural_runtime_demo PRIVATE onnxruntime)
    target_compile_definitions(nosp_neural_runtime_demo PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
endif()

# 2D Telemetry & Profiling Overlay (plan_telemetry_overlay_hud.md)
nosp_add_example(nosp_telemetry_hud_demo
    CATEGORY "Render Engine"
    TITLE "Telemetry Overlay HUD & Profiling"
    SUMMARY "Real-time engine telemetry dashboard displaying live FPS, frame times, synthesized query latencies, neural inference times, and rolling performance graphs (FPS, query latency histogram, headroom % tracking)."
    KEYS "F1/H Toggle Telemetry Card, G Toggle Graph Panel, TAB Cycle Backend Name, Mouse Orbit"
    LIBS nosp_example_framework raylib
    SOURCES
        src/render/TelemetryHudDemo.cpp
        src/render/TelemetryOverlayHUD.cpp
)

# Oriented Coordinate Transforms & PCA Splits (plan_pca_oriented_partitioner.md)
nosp_add_example(nosp_oriented_split_demo
    CATEGORY "Spatial Indexing"
    TITLE "Oriented Split & PCA Partition"
    SUMMARY "Non-axis-aligned spatial partitioning demonstrator comparing PCA-oriented hierarchical bounding boxes (depth-colored with split hints) against an arbitrary rotated local coordinate frame with interactive pitch/yaw controls and live frustum culling."
    KEYS "TAB Toggle PCA vs Oriented, Q/E Yaw Normal (Y), W/S Pitch Normal (X), R Reset to +Z"
    LIBS nosp_example_framework raylib
    SOURCES
        src/spatial/OrientedSplitDemo.cpp
        src/spatial/PCAOrientedIndex.cpp
        src/spatial/OrientedTreeWrapper.cpp
        src/spatial/BruteForceIndex.cpp
)
# -----------------------------------------------------------------------------
# Viewpoint cost profiling & frustum-ray heatmaps (Task 21). Headless metrics
# come from ViewpointMetricProfiler (inverse view-projection unprojection);
# this target only visualizes them.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/camera/ViewpointProfilerDemo.cpp")
    nosp_add_example(nosp_viewpoint_profiler_demo
        CATEGORY "Camera & Rig"
        TITLE "Viewpoint Metric Profiler & Heatmap"
        SUMMARY "Frustum ray grid profiler displaying in real time an M x M ray grid, depth/hit heatmaps over the grid, continuous split-plane cost curves per axis with best-split markers, and spherical viewpoint hit statistics."
        KEYS "R Resample Jitter Seed, SPACE Pause Orbit, G Cycle Grid (16->32->64), UP/DOWN Density"
        LIBS nosp_example_framework raylib
        SOURCES
            src/camera/ViewpointProfilerDemo.cpp
            src/camera/OrbitRig.cpp
            src/camera/ViewpointMetricProfiler.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/TraversalKernel.cpp
    )
endif()

# -----------------------------------------------------------------------------
# Catmull-Rom trajectory smoother demo (Task 24). Interactive preview of the
# resampled path; the smoother itself is a pure-math core module.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/camera/TrajectorySmootherDemo.cpp")
    nosp_add_example(nosp_trajectory_smoother_demo
        CATEGORY "Camera & Rig"
        TITLE "Catmull-Rom Trajectory Smoother"
        SUMMARY "Camera trajectory interpolation demonstrator. Generates discrete OrbitPose samples, fits a continuous Catmull-Rom spline curve with arc-length reparameterization, and animates a smooth camera fly-through along the path."
        KEYS "SPACE Pause/Resume Animation, LEFT/RIGHT Scrub Parameter t Along Path, ESC Quit"
        SOURCES
            src/camera/TrajectorySmootherDemo.cpp
            src/camera/TrajectorySmoother.cpp
            src/camera/OrbitRig.cpp
    )
endif()

# -----------------------------------------------------------------------------
# Live side-by-side backend comparison GUI (Task 25). Links every baseline
# backend so the registry can switch between them at runtime.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/benchmark/BenchmarkGuiDemo.cpp")
    # INCLUDE_DIRS / SYSTEM_INCLUDE_DIRS are exactly the ones this target used
    # before the migration: external/Octree/include is a normal include dir,
    # while the sparse_spatial_hash and bvh headers are third-party (-isystem).
    nosp_add_example(nosp_benchmark_gui_demo
        CATEGORY "Benchmark"
        TITLE "Benchmark GUI Comparison"
        SUMMARY "Live side-by-side performance comparison of the 5 spatial-partitioning backends (BruteForce, UniformGrid, Octree, BVH, PCAOriented) on dynamic boxes with rolling latency graphs, memory bars, culling meter, and interactive toggle UI."
        KEYS "1..5 Backends, TAB Orbit Mode, +/- Instance Count (500..20k), P Pause, R Reset, H HUD"
        LIBS nosp_example_framework raylib
        SYSTEM_INCLUDE_DIRS
            ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src
        SOURCES
            src/benchmark/BenchmarkGuiDemo.cpp
            src/spatial/BruteForceIndex.cpp
            src/spatial/UniformGridIndex.cpp
            src/spatial/OctreeIndex.cpp
            src/spatial/BVHIndex.cpp
            src/spatial/PCAOrientedIndex.cpp
            src/render/TelemetryOverlayHUD.cpp
            src/render/PartitionGizmo.cpp
            # PartitionGizmo.cpp's view-depth code calls into the spatial splitter
            # (ClampViewDepthT/ComputeViewDepthInterval/BuildViewDepthSplit/DepthAt in
            # ViewAlignedSplitter.cpp, which needs MeshSplitter.cpp). Both must be
            # linked here or the whole-object MinGW link leaves unresolved symbols.
            src/spatial/ViewAlignedSplitter.cpp
            src/spatial/MeshSplitter.cpp
    )
    if(NOSP_BUILD_TESTS)
        # The headless --selftest builds all 5 backends and compares each to the
        # oracle as a SET over 64 viewpoints (set-exact-parity). Its timings
        # are printed only, never asserted; the pass condition is the parity
        # verdict line.
        add_test(NAME benchmark_gui_demo_selftest
            COMMAND nosp_benchmark_gui_demo --selftest)
        set_tests_properties(benchmark_gui_demo_selftest PROPERTIES
            PASS_REGULAR_EXPRESSION "RESULT: all backends report parity OK"
            LABELS "bench;smoke"
            TIMEOUT 120
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()

# -----------------------------------------------------------------------------
# Feature Example Demos, Stage 1 (plan_feature_example_demos.md). Standalone
# interactive Raylib demonstrators; each owns its main() and is excluded from
# NOSP_CORE_SOURCES by the *Demo.cpp glob filter above.
# -----------------------------------------------------------------------------

# 2D Lambert equal-area viewpoint radar HUD (Item 1.1)
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/render/ViewpointRadarDemo.cpp")
    nosp_add_example(nosp_viewpoint_radar_demo
        CATEGORY "Camera & Rig"
        TITLE "2D Lambert Viewpoint Coverage Radar"
        SUMMARY "2D Lambert azimuthal equal-area projection radar HUD. Displays 256 Fibonacci-sphere training viewpoints on a circular unit disc with live camera heading cone, FOV blip, and out-of-bounds trajectory warnings."
        KEYS "SPACE Pause Orbit, H Toggle Radar HUD, G Toggle Orbit Rings, TAB Cycle Layers, R Reset"
        SOURCES
            src/render/ViewpointRadarDemo.cpp
            src/render/ViewpointRadar.cpp
            src/camera/OrbitRig.cpp
    )
endif()

# DrawMeshInstanced 10,000+ instance stress demo (Item 1.2)
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/render/InstancedRendererDemo.cpp")
    nosp_add_example(nosp_instanced_renderer_demo
        CATEGORY "Render Engine"
        TITLE "Instanced Renderer Stress Test"
        SUMMARY "High-throughput hardware-instanced mesh submission stress test. Spawns 10,000+ instances in a 100x100x100 volume, evaluates frustum culling against camera, and submits chunks via DrawMeshInstanced (up to 8,192/batch) with zero heap allocations."
        KEYS "SPACE Pause Auto-sweep, H Telemetry HUD, G Toggle Gizmos, TAB Render Mode, WASD Pan Rig"
        LIBS nosp_example_framework raylib
        SOURCES
            src/render/InstancedRendererDemo.cpp
            src/render/InstancedRenderer.cpp
            src/spatial/BruteForceIndex.cpp
            src/camera/OrbitRig.cpp
    )
endif()

if(NOSP_BUILD_TESTS AND TARGET nosp_viewpoint_radar_demo)
    add_test(NAME viewpoint_radar_demo_cap
        COMMAND nosp_viewpoint_radar_demo --smoke 5 --pitch 1.3)
    set_tests_properties(viewpoint_radar_demo_cap PROPERTIES
        LABELS "smoke;gui" TIMEOUT 60
        PASS_REGULAR_EXPRESSION "RADAR cap_radius=0.3873 extrapolating=1")
    add_test(NAME viewpoint_radar_demo_outside_cap
        COMMAND nosp_viewpoint_radar_demo --smoke 5 --pitch 0.2)
    set_tests_properties(viewpoint_radar_demo_outside_cap PROPERTIES
        LABELS "smoke;gui" TIMEOUT 60
        PASS_REGULAR_EXPRESSION "RADAR cap_radius=0.3873 extrapolating=0")
endif()

# Interactive preset switcher showcase (Item 1.3)
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/render/ViewerPresetsDemo.cpp")
    nosp_add_example(nosp_viewer_presets_demo
        CATEGORY "Render Engine"
        TITLE "Interactive Viewer Presets Switcher"
        SUMMARY "Unified interactive preset switcher cycling between Orbit Inspection, Spatial Partition, and Telemetry HUD modes behind one ViewerController, driven by synthetic telemetry and hotkey overlay guide."
        KEYS "1/2/3 Switch Preset, TAB Cycle Presets, SPACE Pause Evolution, H Help Guide, G Gizmos"
        LIBS nosp_example_framework raylib
        SOURCES
            src/render/ViewerPresetsDemo.cpp
            src/render/ViewerPresets.cpp
            src/render/ViewpointRadar.cpp
            src/render/TelemetryOverlayHUD.cpp
            src/render/PartitionGizmoVisualizer.cpp
            src/camera/OrbitRig.cpp
    )
endif()

# -----------------------------------------------------------------------------
# Feature Example Demos, Stage 2 (plan_feature_example_demos.md). Standalone
# interactive Raylib demonstrators for the spatial partitioning features; each
# owns its main() and is excluded from NOSP_CORE_SOURCES by the *Demo.cpp glob
# filter above.
# -----------------------------------------------------------------------------

# View-adaptive dual sub-volume + oracle parity visualizer (Item 2.1)
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/NOSPNeuralIndexDemo.cpp")
    nosp_add_example(nosp_neural_index_demo
        CATEGORY "Spatial Indexing"
        TITLE "Neural Spatial Index"
        SUMMARY "NOSPNeuralIndex demo. Learned spatial index that classifies visibility against frustum planes as a drop-in SpatialIndex, compared live against BruteForceIndex ground truth."
        KEYS "SPACE Pause Orbit, H Help, G Toggle Wireframe, TAB Toggle Mode, D Distribution, C 1k / 10k, P Predictor (DominantAxis / Oracle), [ / ] View-Depth Offset, R Reset Camera"
        SOURCES
            src/spatial/NOSPNeuralIndexDemo.cpp
            src/spatial/NOSPNeuralIndex.cpp
            src/spatial/OracleSplitPredictor.cpp
            src/spatial/InstanceCullingLabeler.cpp
            src/spatial/BruteForceIndex.cpp
            src/spatial/ViewAlignedSplitter.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/PartitionConfigSchema.cpp
            src/camera/OrbitRig.cpp
            src/camera/TrajectorySmoother.cpp
            src/benchmark/SceneGenerator.cpp
            src/render/MeshAsset.cpp
            src/render/FrustumExtractor.cpp
    )
    # Off by default: the driver's GPU choice stays the default, so numbers
    # from a default build remain comparable. ON exports the hybrid-graphics
    # hints that ask for the discrete GPU (build it in build-variants/<name>).
    option(NOSP_DEMO_PREFER_DISCRETE_GPU "nosp_neural_index_demo asks for the discrete GPU" OFF)
    if(NOSP_DEMO_PREFER_DISCRETE_GPU)
        target_compile_definitions(nosp_neural_index_demo PRIVATE NOSP_PREFER_DISCRETE_GPU)
    endif()
    if(NOSP_BUILD_TESTS)
        # Exit code AND report content: every phase row present with a positive
        # mean (audit_20261007-222345 W4).
        add_test(NAME neural_index_demo_bench_smoke
            COMMAND ${CMAKE_COMMAND} -DEXE=$<TARGET_FILE:nosp_neural_index_demo> -DMODE=report
                    -P ${CMAKE_SOURCE_DIR}/cmake/scripts/neural_index_demo_check.cmake
        )
        # gui: both modes draw real frames in a window (--bench-frames / --smoke).
        set_tests_properties(neural_index_demo_bench_smoke PROPERTIES
            LABELS "bench;smoke;gui"
            TIMEOUT 60
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        )
        # HTP row D: the same frame captured with and without --bench-frames is
        # byte-identical (audit_20261007-222345 W2).
        add_test(NAME neural_index_demo_bench_shot_parity
            COMMAND ${CMAKE_COMMAND} -DEXE=$<TARGET_FILE:nosp_neural_index_demo> -DMODE=shot
                    -DOUT_DIR=${CMAKE_BINARY_DIR}/neural_index_demo_shots
                    -P ${CMAKE_SOURCE_DIR}/cmake/scripts/neural_index_demo_check.cmake
        )
        set_tests_properties(neural_index_demo_bench_shot_parity PROPERTIES
            LABELS "bench;smoke;gui"
            TIMEOUT 120
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        )
        # --bench-gpu timer: every GPU timer row present, Bunnies > 0, no
        # stalled reads (plan_gpu_timer_queries_demo.md, HTP row U).
        add_test(NAME neural_index_demo_bench_gpu_timer
            COMMAND ${CMAKE_COMMAND} -DEXE=$<TARGET_FILE:nosp_neural_index_demo> -DMODE=gpu
                    -P ${CMAKE_SOURCE_DIR}/cmake/scripts/neural_index_demo_check.cmake
        )
        set_tests_properties(neural_index_demo_bench_gpu_timer PROPERTIES
            LABELS "bench;smoke;gui"
            TIMEOUT 60
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        )
        # HTP N: an unusable timer is refused (exit 3), never silently skipped;
        # the env hook stands in for a GPU without timer queries.
        add_test(NAME neural_index_demo_bench_gpu_timer_unavailable
            COMMAND nosp_neural_index_demo --bench-frames 5 --bench-gpu timer
        )
        set_tests_properties(neural_index_demo_bench_gpu_timer_unavailable PROPERTIES
            LABELS "bench;smoke;gui"
            ENVIRONMENT "NOSP_GPU_TIMER_FORCE_UNAVAILABLE=1"
            PASS_REGULAR_EXPRESSION "GPU timer unavailable: forced by NOSP_GPU_TIMER_FORCE_UNAVAILABLE=1"
            TIMEOUT 60
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        )
        # gpu-timer-residual-checks: the hook values below inject each real failure
        # condition into the SAME refusal branch the driver would reach.
        add_test(NAME neural_index_demo_bench_gpu_timer_null_entry
            COMMAND nosp_neural_index_demo --bench-frames 5 --bench-gpu timer
        )
        set_tests_properties(neural_index_demo_bench_gpu_timer_null_entry PROPERTIES
            LABELS "bench;smoke;gui"
            ENVIRONMENT "NOSP_GPU_TIMER_FORCE_UNAVAILABLE=null-entry"
            PASS_REGULAR_EXPRESSION "GPU timer unavailable: glQueryCounter could not be loaded"
            TIMEOUT 60
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        )
        add_test(NAME neural_index_demo_bench_gpu_timer_zero_bits
            COMMAND nosp_neural_index_demo --bench-frames 5 --bench-gpu timer
        )
        set_tests_properties(neural_index_demo_bench_gpu_timer_zero_bits PROPERTIES
            LABELS "bench;smoke;gui"
            ENVIRONMENT "NOSP_GPU_TIMER_FORCE_UNAVAILABLE=zero-bits"
            PASS_REGULAR_EXPRESSION "GPU timer unavailable: GL_TIMESTAMP has 0 counter bits"
            TIMEOUT 60
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        )
        # A bad --bench-gpu value is refused before any window opens (exit 3).
        add_test(NAME neural_index_demo_bench_gpu_bad_value
            COMMAND nosp_neural_index_demo --bench-frames 5 --bench-gpu sometimes
        )
        set_tests_properties(neural_index_demo_bench_gpu_bad_value PROPERTIES
            LABELS "smoke"
            PASS_REGULAR_EXPRESSION "--bench-gpu must be off, timer or finish"
            TIMEOUT 30
        )
    endif()
endif()

# Binned-SAH BVH hierarchy / level-of-detail wireframe visualizer (Item 2.2)
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/TinyBVHDemo.cpp")
    nosp_add_example(nosp_tinybvh_demo
        CATEGORY "Spatial Indexing"
        TITLE "TinyBVH Backend"
        SUMMARY "TinyBVH spatial index backend demo. Ray-query traversal powered by tinybvh, benchmarked against the native NOSP partitions for build time and query latency."
        KEYS "UP/DOWN Depth Level, R Reset, Mouse Drag Orbit, ESC Quit"
        LIBS nosp_example_framework raylib
        SOURCES
            src/spatial/TinyBVHDemo.cpp
            src/spatial/TinyBVHIndex.cpp
            src/spatial/TinyBVHImpl.cpp
            src/spatial/BruteForceIndex.cpp
            src/spatial/PartitionConfigSchema.cpp
    )
    # Not gui: TinyBVHDemo.cpp skips InitWindow when --smoke is given, so its smoke
    # test is headless (the helper labels every smoke test gui).
    if(NOSP_BUILD_TESTS AND TEST smoke_nosp_tinybvh_demo)
        set_tests_properties(smoke_nosp_tinybvh_demo PROPERTIES LABELS "smoke;examples")
    endif()
endif()

# Continuous SAH vs neural-prediction efficiency ratio (eta) visualizer (Item 2.3)
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/HeadroomEvaluatorDemo.cpp")
    # The one recategorization the plan sanctions (plan_examples_category_folders
    # section 1.2 item 2): this demo scores PredictionRecords against
    # GroundTruthViewRecords, i.e. it evaluates, it does not benchmark. The old
    # "Benchmark" category is recorded in the manifest as moved_from so the
    # dashboard can show where the card came from.
    nosp_add_example(nosp_headroom_evaluator_demo
        CATEGORY "Training & Evaluation"
        MOVED_FROM "Benchmark"
        TITLE "Headroom Evaluator"
        SUMMARY "Headroom evaluation HUD. Compares PredictionRecords against GroundTruthViewRecords to quantify accuracy headroom, miss rates, and budget of the current spatial index configuration."
        KEYS "SPACE Next View, TAB Cycle Axis Plot, H Toggle Help, ESC Quit"
        SOURCES
            src/spatial/HeadroomEvaluatorDemo.cpp
            src/spatial/HeadroomEvaluator.cpp
        # placeholder-elimination-guard: the demo scores a real dataset against real
        # predictions (no synthesized data); the smoke uses the E09 bound-run fixture.
        SMOKE_ARGS
            --dataset "${CMAKE_BINARY_DIR}/fixtures/e09/bunny_fixture.nospds"
            --predictions "${CMAKE_BINARY_DIR}/fixtures/e09/bound_run/m2_predictions_interleaved.csv"
        SMOKE_FIXTURES e09_bound_run
    )
endif()

# -----------------------------------------------------------------------------
# Demo smoke tests are registered by nosp_add_example() itself (see
# cmake/NospExamples.cmake), so there is no hand-maintained list here any more.
# Every example declared through the helper gets a smoke_<target> CTest running
# `--smoke 30` from the source root with a "SMOKE OK" output gate; an example
# added without the helper therefore cannot be smoked and fails
# tests/lint/test_examples_manifest.py. The old NOSP_DEMO_SMOKE_TESTS variable
# and its foreach loop were removed by plan_examples_category_folders.md
# (stage 2 item 1).
# -----------------------------------------------------------------------------

# -----------------------------------------------------------------------------
# Example manifest lint (plan_examples_category_folders.md stage 3 item 1).
# tests/lint/test_examples_manifest.py folds the three views of the examples --
# the generated manifest, the executables on disk, and scripts/dashboard.html --
# into one pass/fail check. Registered only when a Python 3 interpreter exists:
# a missing interpreter is a SKIP, not a configure error, because every other
# target in this project is C++ and must stay buildable without Python.
# -----------------------------------------------------------------------------
if(NOSP_BUILD_TESTS)
    find_package(Python3 QUIET COMPONENTS Interpreter)
    # ctest-python-version-mismatch: .agents/dependencies.md asks for Python >= 3.10, but
    # both dev machines run 3.9 (the training venv too) and the lint tests pass there, so
    # an older interpreter is reported, not refused.
    if(Python3_Interpreter_FOUND AND Python3_VERSION VERSION_LESS 3.10)
        message(WARNING "NOSP: Python ${Python3_VERSION} at ${Python3_EXECUTABLE} is older than the "
                        "documented minimum 3.10; the Python lint tests still run on it.")
    endif()
    if(Python3_Interpreter_FOUND)
        add_test(NAME examples_manifest_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_examples_manifest.py"
                    "${CMAKE_BINARY_DIR}"
                    "${CMAKE_CURRENT_SOURCE_DIR}"
        )
        set_tests_properties(examples_manifest_lint PROPERTIES
            LABELS "lint"
            TIMEOUT 120
        )
        message(STATUS "NOSP: examples_manifest_lint registered (Python3: ${Python3_EXECUTABLE})")

        # example-review-viewer (plan_example_review_viewer.md Stage 3 Item 3): the
        # stdlib web viewer's units (fixture repo; no build or venv needed) and its
        # server contract (a real server.py process, fake .bat examples).
        # pipeline-runner-orchestrator: tools/pipeline HTP on the real tools at
        # tiny sizes (needs the training venv; ~60 s measured 2026-10-16).
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
            add_test(NAME pipeline_orchestrator
                COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                        "${CMAKE_CURRENT_SOURCE_DIR}/tools/pipeline/tests/test_orchestrator.py")
            set_tests_properties(pipeline_orchestrator PROPERTIES
                LABELS "pipeline" TIMEOUT 600 RUN_SERIAL TRUE
                WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
            # partitioner-gradient model4-train-export: records.bin reader, loss,
            # determinism, Gate 1 refusal and ONNX parity on tiny synthetic data.
            add_test(NAME model4_training
                COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                        -m pytest -q "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/tests/test_model4.py")
            set_tests_properties(model4_training PROPERTIES
                TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
            # pipeline-e2e-acceptance-suite: the bunny end to end at test scale
            # (harness, sha chain, determinism, negatives; ~75 s measured
            # 2026-10-28). CI excludes it with the `pipeline` label regex.
            if(NOSP_E2E)
                add_test(NAME pipeline_e2e
                    COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                            "${CMAKE_CURRENT_SOURCE_DIR}/tools/pipeline/tests/test_e2e.py")
                set_tests_properties(pipeline_e2e PROPERTIES
                    LABELS "pipeline_e2e" TIMEOUT 900 RUN_SERIAL TRUE
                    WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
            endif()
        endif()

        add_test(NAME viewer_unit
            COMMAND "${Python3_EXECUTABLE}" -m unittest test_viewer_sources test_viewer_decisions
                    test_viewer_interpret test_viewer_security
        )
        set_tests_properties(viewer_unit PROPERTIES
            LABELS "lint" TIMEOUT 60
            WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/tests/viewer")
        if(WIN32)
            add_test(NAME viewer_server_contract
                COMMAND "${Python3_EXECUTABLE}" -m unittest test_viewer_server_contract)
            set_tests_properties(viewer_server_contract PROPERTIES
                LABELS "lint" TIMEOUT 120
                WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/tests/viewer")
        endif()

        # plan_playground_fake_data_purge Stage 2 Item 4: no fake data in playground flows
        # (PLAYGROUND_RULES.md rule 9). The script's own seeded self-test runs first.
        add_test(NAME playground_rule9_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_playground_rule9.py"
                    "${CMAKE_CURRENT_SOURCE_DIR}"
        )
        set_tests_properties(playground_rule9_lint PROPERTIES LABELS "lint" TIMEOUT 120)

        # root-directory-hygiene-cleanup: no loose files or folders at the
        # repository root beyond tests/lint/root_allowlist.txt.
        add_test(NAME root_hygiene_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_root_hygiene.py"
                    "${CMAKE_CURRENT_SOURCE_DIR}"
        )
        set_tests_properties(root_hygiene_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # benchmark-option-default-alignment: option, presets and build scripts
        # must agree on the NOSP_BUILD_BENCHMARKS default.
        add_test(NAME benchmark_option_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_build_entry_points_agree.py"
        )
        set_tests_properties(benchmark_option_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # hardware-environment-preflight: the preflight's checks on recorded real
        # data (2026-10-11 Radeon + RTX 3080 reports, machines.json, this machine's
        # CIM facts). Windows only: the facts come from CIM.
        if(WIN32)
            add_test(NAME hardware_preflight_selftest
                COMMAND "${Python3_EXECUTABLE}"
                        "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/preflight.py" --self-test
            )
            set_tests_properties(hardware_preflight_selftest PROPERTIES LABELS "lint" TIMEOUT 120)
        endif()

        # backlog-tick-consistency-lint: a ticked [x] parent may not keep open [ ]
        # sub-tasks. Ratchet against tests/lint/todo_tick_baseline.txt (may only shrink).
        add_test(NAME todo_tick_consistency_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_todo_tick_consistency.py"
        )
        set_tests_properties(todo_tick_consistency_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # view-depth-report-md-restatement: the report is generated from the CSV that
        # bunny_view_depth_headroom rewrites; a changed CSV without a regenerated report fails.
        add_test(NAME view_depth_report_drift_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tools/docs/build_view_depth_root_plane_report.py" --check
        )
        set_tests_properties(view_depth_report_drift_lint PROPERTIES
            LABELS "lint" TIMEOUT 60 RESOURCE_LOCK view_depth_evidence)

        # subcategory-sync (2026-10-28): an entry mirrored across backlog files must
        # carry one tick state (shrink-only baseline of today's mismatches).
        add_test(NAME todo_mirror_consistency_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_todo_mirror_consistency.py"
        )
        set_tests_properties(todo_mirror_consistency_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # concurrent-unattributed-writes-to-backlog done-when-consistency-gate: a
        # ticked entry whose Done-when / Result says UNMET / NOT MET fails (baseline
        # of today's offenders, shrink-only).
        add_test(NAME todo_done_when_consistency_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_todo_done_when_consistency.py"
        )
        set_tests_properties(todo_done_when_consistency_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # integrity-relink-not-flagged-observation: a rebuilt / deleted recorded
        # binary makes integrity.py report BROKEN (temp tree, _shared untouched).
        add_test(NAME integrity_relink_flagged
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_integrity_relink_flagged.py"
        )
        set_tests_properties(integrity_relink_flagged PROPERTIES LABELS "lint" TIMEOUT 60)

        # placeholder-elimination-guard: no placeholder token (StubPredictor, SynthesizeData,
        # GenerateSyntheticScene, dummy ONNX, ...) outside tests/ unless allowlisted with an
        # owner entry; stale allowlist lines fail too (tests/lint/placeholder_allowlist.txt).
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_no_placeholders.py")
            add_test(NAME placeholder_guard_lint
                COMMAND "${Python3_EXECUTABLE}"
                        "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_no_placeholders.py"
                        "${CMAKE_CURRENT_SOURCE_DIR}"
            )
            set_tests_properties(placeholder_guard_lint PROPERTIES LABELS "lint" TIMEOUT 60)
            # The lint's own seeded checks (new hit fails, tests/ ignored, allowlist
            # passes, stale and malformed allowlist lines fail).
            add_test(NAME placeholder_guard_selftest
                COMMAND "${Python3_EXECUTABLE}"
                        "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_no_placeholders.py" --selftest
            )
            set_tests_properties(placeholder_guard_selftest PROPERTIES LABELS "lint" TIMEOUT 60)
        endif()

        # critical-path-graph-regeneration (drift-check): the generated block between the
        # critical-path markers in todo.md must equal what the Depends on / Blocks data produce.
        find_program(NOSP_NODE_EXECUTABLE node)
        if(NOSP_NODE_EXECUTABLE AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/.ignore/scripts/critical-path.mjs")
            add_test(NAME todo_critical_path_drift_lint
                COMMAND "${NOSP_NODE_EXECUTABLE}"
                        "${CMAKE_CURRENT_SOURCE_DIR}/.ignore/scripts/critical-path.mjs"
                        --check "${CMAKE_CURRENT_SOURCE_DIR}/.ignore/todo/todo.md"
                WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
            )
            set_tests_properties(todo_critical_path_drift_lint PROPERTIES LABELS "lint" TIMEOUT 60)
        endif()

        # audit-citation-lint: every path / path:line an audit cites must exist and be in
        # range. Ratchet against tests/lint/audit_citation_baseline.txt (may only shrink).
        add_test(NAME audit_citation_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_audit_citations.py"
        )
        set_tests_properties(audit_citation_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # orbit-generator-reconciliation stage 2: the camera quaternion
        # conventions have one implementation (CameraQuaternion.hpp).
        add_test(NAME one_quaternion_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_one_quaternion.py"
        )
        set_tests_properties(one_quaternion_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # plan_cmake_glob_hygiene.md: NOSP_ENTRY_POINT_SOURCES must list exactly the
        # core-glob files that define main() (also enforced at configure time).
        add_test(NAME cmake_entry_point_allowlist_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_cmake_entry_point_allowlist.py"
        )
        set_tests_properties(cmake_entry_point_allowlist_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # doc/ideas: every playground idea has a catalog entry and a README card, and their
        # links resolve (tools/docs/build_ideas_docs.py generates them).
        add_test(NAME ideas_docs_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_ideas_docs.py"
        )
        set_tests_properties(ideas_docs_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # winning_ideas: every graduated copy still matches its MANIFEST.sha256, keeps its
        # playground GRADUATED.md marker and its catalog key (tools/docs/graduate_idea.py).
        add_test(NAME winning_ideas_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_winning_ideas.py"
        )
        set_tests_properties(winning_ideas_lint PROPERTIES LABELS "lint" TIMEOUT 120)

        # plan_partition_gizmo_vs_visualizer_name_collision.md: the target lists in
        # the PartitionGizmo / PartitionGizmoVisualizer doc-comments match this file.
        add_test(NAME gizmo_role_comments_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_gizmo_role_comments.py"
        )
        set_tests_properties(gizmo_role_comments_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # heuristic-cache-validity-audit (playground-binary-in-key): resumed stages and
        # cached datasets are invalidated by a rebuilt C++ tool.
        add_test(NAME playground_binary_keys_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_playground_binary_keys.py"
        )
        set_tests_properties(playground_binary_keys_lint PROPERTIES LABELS "lint" TIMEOUT 120)

        # render-demo-link-graph-latent-gap: render-only TUs (gizmo visualizer + demo)
        # use only header-only spatial types, so their spatial-free link stays valid.
        add_test(NAME render_only_spatial_use_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_render_only_spatial_use.py"
        )
        set_tests_properties(render_only_spatial_use_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # perf-budget-tests-serial: wall-clock budgets only behind --perf (<name>_perf).
        add_test(NAME no_wallclock_budget_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_no_wallclock_budget_outside_perf.py"
        )
        set_tests_properties(no_wallclock_budget_lint PROPERTIES LABELS "lint" TIMEOUT 60)

        # plan_playground_integrity_check Stage 3 (PLAYGROUND_RULES.md rule 10): the external
        # integrity checker must catch its seeded bad flows, pass the good one, keep the
        # stale-resume fix, and hold on the real tree. It imports flows (--describe-gate), so
        # it runs under the interpreter the launchers use (_shared/env.bat) when present.
        set(NOSP_PLAYGROUND_PY "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
        if(NOT EXISTS "${NOSP_PLAYGROUND_PY}")
            set(NOSP_PLAYGROUND_PY "${Python3_EXECUTABLE}")
        endif()
        add_test(NAME playground_integrity_selftest
            COMMAND "${NOSP_PLAYGROUND_PY}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_playground_integrity.py"
                    "${CMAKE_CURRENT_SOURCE_DIR}"
        )
        # decide-selftest-saturation-timeout: ~48 s alone but past 300 s with every core
        # busy, so it runs alone rather than with a larger timeout.
        set_tests_properties(playground_integrity_selftest PROPERTIES LABELS "lint" TIMEOUT 300 RUN_SERIAL TRUE)
        # perf-budget-tests-serial: its P1 wall-clock budget (< 30 s) runs only here.
        add_test(NAME playground_integrity_selftest_perf
            COMMAND "${NOSP_PLAYGROUND_PY}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_playground_integrity.py"
                    "${CMAKE_CURRENT_SOURCE_DIR}" --perf
        )
        set_tests_properties(playground_integrity_selftest_perf PROPERTIES LABELS "perf" RUN_SERIAL TRUE TIMEOUT 300)

        # audit_20261006-182259 W1/B5: the launcher contract + hardening, against
        # the real server on a free localhost port.
        if(WIN32)
            add_test(NAME dashboard_launcher
                COMMAND "${Python3_EXECUTABLE}"
                        "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_dashboard_launcher.py"
                        "${CMAKE_CURRENT_SOURCE_DIR}")
            set_tests_properties(dashboard_launcher PROPERTIES LABELS "lint" TIMEOUT 120)
        endif()
        # audit_20261006-182259 W3: examples call the real pipeline code.
        add_test(NAME examples_real_code_path
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_examples_real_code_path.py"
                    "${CMAKE_CURRENT_SOURCE_DIR}")
        set_tests_properties(examples_real_code_path PROPERTIES LABELS "lint" TIMEOUT 60)
        # demo-scenedraw-helper-migration: no duplicated draw/orbit helpers in
        # any src/**/*Demo.cpp, plus a seeded-violation self-check.
        add_test(NAME demo_helper_duplication
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_demo_helper_duplication.py"
                    "${CMAKE_CURRENT_SOURCE_DIR}")
        set_tests_properties(demo_helper_duplication PROPERTIES LABELS "lint" TIMEOUT 60)
        add_test(NAME demo_helper_duplication_selftest
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_demo_helper_duplication.py"
                    "${CMAKE_CURRENT_SOURCE_DIR}" --selftest)
        set_tests_properties(demo_helper_duplication_selftest PROPERTIES LABELS "lint" TIMEOUT 60)
        # hud-overlay-rects-single-source Stage 3 Item 2: no example view draw
        # path may read a shell layout slot -- overlay geometry must come from the
        # rects the collision test checks. Carries its own seeded self-check.
        add_test(NAME overlay_geometry_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_overlay_geometry.py"
                    "${CMAKE_CURRENT_SOURCE_DIR}")
        set_tests_properties(overlay_geometry_lint PROPERTIES LABELS "lint" TIMEOUT 60)
        # audit_20261006-182259 W2: manifest determinism across two configures.
        add_test(NAME examples_manifest_deterministic
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_manifest_determinism.py"
                    "${CMAKE_BINARY_DIR}" "${CMAKE_CURRENT_SOURCE_DIR}")
        set_tests_properties(examples_manifest_deterministic PROPERTIES LABELS "lint" TIMEOUT 600)
        # Lint files that existed under tests/lint/ with no CTest registration (registered 2026-11-18, owner item 129 guards).
        add_test(NAME failure_breakdown_helpers_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_failure_breakdown_helpers.py"
        )
        set_tests_properties(failure_breakdown_helpers_lint PROPERTIES LABELS "lint" TIMEOUT 60)
        add_test(NAME queue_todo_ids_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_queue_todo_ids.py"
        )
        set_tests_properties(queue_todo_ids_lint PROPERTIES LABELS "lint" TIMEOUT 60)
        add_test(NAME no_cpu_network_work_lint
            COMMAND "${Python3_EXECUTABLE}"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_no_cpu_network_work.py"
        )
        set_tests_properties(no_cpu_network_work_lint PROPERTIES LABELS "lint" TIMEOUT 120)
        # test_idea_lineage.py has pytest-style tests and no __main__: run it under pytest in the repo venv.
        add_test(NAME idea_lineage_lint
            COMMAND "${NOSP_PLAYGROUND_PY}" -m pytest -q
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/test_idea_lineage.py"
        )
        set_tests_properties(idea_lineage_lint PROPERTIES LABELS "lint" TIMEOUT 120)
        # The run-queue tools' own unit tests (tools/runq/tests; registered 2026-11-19, owner item 159 (j)).
        add_test(NAME runq_tools_tests
            COMMAND "${NOSP_PLAYGROUND_PY}" -m pytest -q -p no:cacheprovider
                    "${CMAKE_CURRENT_SOURCE_DIR}/tools/runq/tests"
        )
        set_tests_properties(runq_tools_tests PROPERTIES LABELS "lint" TIMEOUT 300)
    else()
        message(STATUS "NOSP: Python3 interpreter not found -- examples_manifest_lint not registered")
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_datagen CLI (own main(); DatagenMain glob filter keeps it out of nosp_app)
# plan_batch_data_collector.md section 3
# -----------------------------------------------------------------------------
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin")
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin")
set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")

# measured-prediction-evaluator / family-comparison-report: the playground flows
# call these from build/bin (playground/_shared/stages.py require_binary).
# per-view-structure-selection (playground/14): every entrant traced per view,
# written to a .nospstruct sidecar. Links the core glob (all backends).
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/StructSelectMain.cpp")
    add_executable(nosp_structsel src/tools/StructSelectMain.cpp)
    target_link_libraries(nosp_structsel PRIVATE nosp_core)
    target_include_directories(nosp_structsel PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_structsel SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Indexicon-Spatial-Library-main/indexes
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/single_include
        ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src)
    target_link_libraries(nosp_structsel PRIVATE raylib)
    if(NOSP_HAVE_ONNXRUNTIME)
        target_link_libraries(nosp_structsel PRIVATE onnxruntime)
        target_compile_definitions(nosp_structsel PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
    endif()
    # The sidecar header must record the ray count actually traced (GenerateRayGrid's bounds).
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
        add_test(NAME structsel_rays_header
            COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                    "${CMAKE_CURRENT_SOURCE_DIR}/tests/tools/test_structsel_rays_header.py"
                    "$<TARGET_FILE:nosp_structsel>")
        set_tests_properties(structsel_rays_header PROPERTIES TIMEOUT 120)
    endif()
endif()

# interactive mode (item 260): winner 62's scorer on a session's mesh. The wrapper includes the winner's source unchanged and
# only points its bunny mesh at the session's mesh.obj (tools/sessions/cpp/session_rjr_scorer.cpp).
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/sessions/cpp/session_rjr_scorer.cpp" AND
   EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/winning_ideas/62_classifier_rejittered_rays/cpp/src/rjr_scorer.cpp")
    add_executable(nosp_session_rjr tools/sessions/cpp/session_rjr_scorer.cpp)
    target_link_libraries(nosp_session_rjr PRIVATE nosp_core nosp_warnings)
    set_target_properties(nosp_session_rjr PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
endif()

# ci-smoke: training environment (schema, lock file, one epoch on a 64-record fixture),
# and the measured-run wrapper's and A/B report's own tests. No binary needed.
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
    add_test(NAME training_env_smoke
        COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe" -m pytest -q
                -p no:cacheprovider "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/tests/test_env_smoke.py")
    set_tests_properties(training_env_smoke PROPERTIES TIMEOUT 300)
    add_test(NAME bench_tools_pytest
        COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe" -m pytest -q
                -p no:cacheprovider "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/tests/test_run_measured_launch.py"
                "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/tests/test_view_depth_ab_report.py"
                "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/tests/test_collect_gate_inputs.py")
    set_tests_properties(bench_tools_pytest PROPERTIES LABELS "lint" TIMEOUT 120)
    add_test(NAME plot_path_tree_smoke
        COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                "${CMAKE_CURRENT_SOURCE_DIR}/tests/tools/test_plot_path_tree.py")
    set_tests_properties(plot_path_tree_smoke PROPERTIES TIMEOUT 120)
    add_test(NAME tune_recursive_predictor_selection
        COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                "${CMAKE_CURRENT_SOURCE_DIR}/tests/tools/test_tune_recursive_predictor.py")
    set_tests_properties(tune_recursive_predictor_selection PROPERTIES TIMEOUT 120)
endif()

# side_budget mode (SideBudgetEvaluator + SidedSplitBuilder + HierarchicalLabeler) is
# linked here only, not through _nosp_pred_eval_sources (~15 other targets).
add_executable(nosp_pred_eval src/tools/PredEvalMain.cpp ${_nosp_pred_eval_sources}
    src/spatial/SideBudgetEvaluator.cpp src/spatial/SidedSplitBuilder.cpp src/spatial/HierarchicalLabeler.cpp)
target_include_directories(nosp_pred_eval PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(nosp_pred_eval SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
target_link_libraries(nosp_pred_eval PRIVATE raylib)

# runtime-inference-replay-runner: the runtime loop (refit gate -> cache ->
# inference -> stabilizer -> rebuild) with a real model on scripted paths.
# online-retraining-trigger (plan Stage 3 Item 3): end-to-end drift -> shard ->
# real trainer -> hot reload -> recovery driver. Run by hand (minutes, Python).
if(NOSP_HAVE_ONNXRUNTIME)
    add_executable(nosp_retrain_e2e src/tools/RetrainE2EMain.cpp)
    target_link_libraries(nosp_retrain_e2e PRIVATE nosp_core)
    target_include_directories(nosp_retrain_e2e PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_retrain_e2e SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Indexicon-Spatial-Library-main/indexes
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/single_include
        ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
        ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src)
    target_link_libraries(nosp_retrain_e2e PRIVATE raylib onnxruntime)
    target_compile_definitions(nosp_retrain_e2e PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
    if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
        # The Done-when as a test: ~65 s measured (base dataset + 2 trainings), 54 s on MSVC
        # 2026-11-06. The GCC CI runner at -j4 took 548 s on 2026-11-05 and passed 600 s on
        # 2026-11-06, so the timeout leaves that runner room; a local hang still ends it.
        add_test(NAME retrain_e2e
            COMMAND "${CMAKE_COMMAND}" "-DPY=${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                    "-DE2E=$<TARGET_FILE:nosp_retrain_e2e>" "-DDATAGEN=$<TARGET_FILE:nosp_datagen>"
                    "-DREPO=${CMAKE_CURRENT_SOURCE_DIR}" "-DOUT=${CMAKE_BINARY_DIR}/retrain_e2e"
                    -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/retrain_e2e.cmake")
        set_tests_properties(retrain_e2e PROPERTIES TIMEOUT 1800 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()

add_executable(nosp_runtime_replay src/tools/RuntimeReplayMain.cpp src/tools/RuntimeReplayVisual.cpp)
target_link_libraries(nosp_runtime_replay PRIVATE nosp_core)
target_include_directories(nosp_runtime_replay PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(nosp_runtime_replay SYSTEM PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/external
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Indexicon-Spatial-Library-main/indexes
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
    ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/single_include
    ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
    ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src)
# nosp_example_framework (defined by cmake/examples/, resolved at generate time)
# supplies the shared plane-quad helper the --visual player draws with.
target_link_libraries(nosp_runtime_replay PRIVATE nosp_example_framework raylib)
if(NOSP_HAVE_ONNXRUNTIME)
    target_link_libraries(nosp_runtime_replay PRIVATE onnxruntime)
    target_compile_definitions(nosp_runtime_replay PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
endif()
# runtime-inference-replay-runner `visual-mode`: the measured-row player opens,
# draws 20 frames of the SAH-only replay and exits 0 (needs a desktop session,
# like the other window smokes).
add_test(NAME runtime_replay_visual_smoke
    COMMAND nosp_runtime_replay --baseline-only --path static --frames 30 --rays 16
            --out "${CMAKE_BINARY_DIR}/runtime_replay_visual_smoke" --visual --smoke 20)
set_tests_properties(runtime_replay_visual_smoke PROPERTIES LABELS "smoke;gui" TIMEOUT 120
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

# collection-flow-viewer `replay-and-verify-all`: re-evaluate a .nospds from
# its provenance and compare every record byte for byte.
# online-retraining-trigger `drift-metric`: brute-force re-scoring of live views
# on a worker thread (the collector's oracle + nosp_pred_eval's fixed-plane score).
if(NOSP_BUILD_TESTS)
    add_executable(nosp_live_view_rescorer_tests tests/spatial/test_live_view_rescorer.cpp
                   src/spatial/LiveViewRescorer.cpp ${_nosp_pred_eval_sources} ${NOSP_MESH_ASSET_SOURCES})
    target_include_directories(nosp_live_view_rescorer_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_live_view_rescorer_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_live_view_rescorer_tests PRIVATE raylib)
    set_target_properties(nosp_live_view_rescorer_tests PROPERTIES RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/tests")
    add_test(NAME live_view_rescorer COMMAND nosp_live_view_rescorer_tests)
    set_tests_properties(live_view_rescorer PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

# tinybvh-backend `sbvh-ray-cost-baseline`: vendored jbikker/tinybvh (binned SAH
# and SBVH) vs the project's SAH builder, all traced by the project's kernel.
add_executable(nosp_tinybvh_compare src/tools/TinyBvhCompareMain.cpp src/spatial/TinyBVHFlat.cpp
               src/spatial/TinyBVHImpl.cpp ${_nosp_pred_eval_sources} ${NOSP_MESH_ASSET_SOURCES})
target_include_directories(nosp_tinybvh_compare PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(nosp_tinybvh_compare SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
target_link_libraries(nosp_tinybvh_compare PRIVATE raylib)
if(NOSP_BUILD_TESTS)
    add_test(NAME tinybvh_compare_smoke COMMAND nosp_tinybvh_compare --views 4 --rays 16)
    set_tests_properties(tinybvh_compare_smoke PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

add_executable(nosp_dataset_verify src/tools/DatasetVerifyMain.cpp src/spatial/DatasetVerifier.cpp
               src/spatial/BatchDataCollector.cpp ${_nosp_pred_eval_sources})
target_include_directories(nosp_dataset_verify PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(nosp_dataset_verify SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
target_link_libraries(nosp_dataset_verify PRIVATE raylib)
# split-family-registry (re-scoped 2026-10-16): collected datasets on the bunny and
# both contrasting meshes re-evaluate byte for byte (families 0 / 1 reproduce).
add_test(NAME three_mesh_reproduce
    COMMAND "${CMAKE_COMMAND}" "-DDATAGEN=$<TARGET_FILE:nosp_datagen>" "-DVERIFY=$<TARGET_FILE:nosp_dataset_verify>"
            "-DOUT=${CMAKE_BINARY_DIR}/three_mesh" "-DREPO=${CMAKE_SOURCE_DIR}"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/three_mesh_reproduce.cmake")
set_tests_properties(three_mesh_reproduce PROPERTIES TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

# hierarchical-collector-integration: --hier writes PATH.hier without changing a
# byte of the flat dataset; threads 1 vs 4 identical; resume / refusals.
add_test(NAME datagen_hier_sidecar
    COMMAND "${CMAKE_COMMAND}" "-DDATAGEN=$<TARGET_FILE:nosp_datagen>"
            "-DOUT=${CMAKE_BINARY_DIR}/datagen_hier_sidecar"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/datagen_hier_sidecar.cmake")
set_tests_properties(datagen_hier_sidecar PROPERTIES TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

# run-config-and-determinism: a dataset regenerates byte for byte from its
# PATH.config.json alone; defaults < --config file < command line.
add_test(NAME datagen_config_replay
    COMMAND "${CMAKE_COMMAND}" "-DDATAGEN=$<TARGET_FILE:nosp_datagen>"
            "-DOUT=${CMAKE_BINARY_DIR}/datagen_config_replay"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/datagen_config_replay.cmake")
set_tests_properties(datagen_config_replay PROPERTIES TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

# knn-active-labelling `knn-active-label-tool`: label only the listed pose ids of a
# collected pool through the collector's per-pose path (+ OUT.active_label.json).
add_executable(nosp_knn_active_label src/tools/KnnActiveLabelMain.cpp src/spatial/DatasetVerifier.cpp
               src/spatial/BatchDataCollector.cpp ${_nosp_pred_eval_sources})
target_include_directories(nosp_knn_active_label PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(nosp_knn_active_label SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
target_link_libraries(nosp_knn_active_label PRIVATE raylib)

# collection-flow-viewer: replay viewer of a collected .nospds (window-free
# model in src/spatial/CollectionViewer.cpp; --verify-all headless).
add_executable(nosp_collection_viewer src/tools/CollectionViewerMain.cpp src/spatial/CollectionViewer.cpp src/spatial/HierarchicalLabeler.cpp
               src/spatial/DatasetVerifier.cpp src/spatial/BatchDataCollector.cpp ${_nosp_pred_eval_sources})
target_include_directories(nosp_collection_viewer PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(nosp_collection_viewer SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
target_link_libraries(nosp_collection_viewer PRIVATE nosp_example_framework raylib)

# split-gallery-viewer: every family of a collected pose side by side.
add_executable(nosp_split_gallery src/tools/SplitGalleryMain.cpp src/spatial/CollectionViewer.cpp src/spatial/HierarchicalLabeler.cpp
               src/spatial/DatasetVerifier.cpp src/spatial/BatchDataCollector.cpp ${_nosp_pred_eval_sources})
target_include_directories(nosp_split_gallery PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(nosp_split_gallery SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
target_link_libraries(nosp_split_gallery PRIVATE nosp_example_framework raylib)
# Gallery on the collection viewer's 32-view fixture: two exports of the same
# poses must give byte-identical tile metadata (D), and the window smoke exits 0.
add_test(NAME split_gallery_export
    COMMAND "${CMAKE_COMMAND}" "-DGALLERY=$<TARGET_FILE:nosp_split_gallery>"
            "-DDATASET=${CMAKE_BINARY_DIR}/cv_fixture.nospds" "-DOUT=${CMAKE_BINARY_DIR}/split_gallery_export"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/split_gallery_export.cmake")
add_test(NAME split_gallery_smoke
    COMMAND nosp_split_gallery --dataset "${CMAKE_BINARY_DIR}/cv_fixture.nospds" --pose 3 --smoke 20)
# gui: --export-png renders each pose in a window before writing it (SplitGalleryMain.cpp).
set_tests_properties(split_gallery_export PROPERTIES FIXTURES_REQUIRED cv_dataset LABELS "smoke;gui"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" TIMEOUT 120)
set_tests_properties(split_gallery_smoke PROPERTIES FIXTURES_REQUIRED cv_dataset LABELS "smoke;gui"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" TIMEOUT 120)
# A real 32-view bunny collection (view_depth camera_to_far sidecar) as the fixture
# for the viewer's CLI: --verify-all must report every record MATCH (exit 0), and
# the window smoke must draw 20 frames and exit 0.
add_test(NAME collection_viewer_fixture
    COMMAND "${CMAKE_COMMAND}" -E rm -f "${CMAKE_BINARY_DIR}/cv_fixture.nospds"
            "${CMAKE_BINARY_DIR}/cv_fixture.nospds.provenance.json" "${CMAKE_BINARY_DIR}/cv_fixture.nospds.nospfam"
            "${CMAKE_BINARY_DIR}/cv_fixture.nospds.ckpt")
add_test(NAME collection_viewer_collect
    COMMAND nosp_datagen --out "${CMAKE_BINARY_DIR}/cv_fixture.nospds" --views 32 --rays 16 --seed 1337
            --families view_depth --view-depth-range camera_to_far)
add_test(NAME collection_viewer_verify_all
    COMMAND nosp_collection_viewer --dataset "${CMAKE_BINARY_DIR}/cv_fixture.nospds" --verify-all)
add_test(NAME collection_viewer_smoke
    COMMAND nosp_collection_viewer --dataset "${CMAKE_BINARY_DIR}/cv_fixture.nospds" --start 5 --smoke 20)
set_tests_properties(collection_viewer_fixture PROPERTIES FIXTURES_SETUP cv_clean)
set_tests_properties(collection_viewer_collect PROPERTIES FIXTURES_REQUIRED cv_clean FIXTURES_SETUP cv_dataset
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" TIMEOUT 300)
set_tests_properties(collection_viewer_verify_all PROPERTIES FIXTURES_REQUIRED cv_dataset
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" TIMEOUT 300)
set_tests_properties(collection_viewer_smoke PROPERTIES FIXTURES_REQUIRED cv_dataset LABELS "smoke;gui"
    WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" TIMEOUT 120)

add_executable(nosp_family_compare
    src/tools/FamilyCompareMain.cpp
    src/spatial/FamilyCompare.cpp
    src/spatial/FamilyAngleReport.cpp
    src/spatial/FamilyCompareChecks.cpp
    ${_nosp_pred_eval_sources}
)
target_include_directories(nosp_family_compare PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(nosp_family_compare SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
target_link_libraries(nosp_family_compare PRIVATE raylib)

if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/DatagenMain.cpp")
    add_executable(nosp_datagen
        src/spatial/DatagenMain.cpp
        src/spatial/BatchDataCollector.cpp
        src/camera/OrbitTrajectory.cpp
        src/spatial/FamilyDatasetFile.cpp
        src/spatial/DatasetProvenance.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/spatial/SplitFamily.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/OrbitRig.cpp
        src/camera/ViewpointMetricProfiler.cpp
        ${NOSP_MESH_ASSET_SOURCES}
    )
    target_include_directories(nosp_datagen PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_datagen SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_datagen PRIVATE raylib)
    # Provenance `build_git_commit` is read at RUN time by nosp_datagen (`git rev-parse
    # HEAD`), never compiled in: a configure-time define changed the binary on every
    # commit and voided the playground verdicts that record its sha256
    # (unexplained-tool-relinks, owner decision 2026-10-17).
    if(WIN32)
        target_link_libraries(nosp_datagen PRIVATE winmm)
    endif()
    # datagen-smoke-deletes-user-output: --smoke must never delete a file it
    # did not create, and must leave nothing behind on a clean run.
    if(NOSP_BUILD_TESTS)
        add_test(NAME datagen_smoke_guard
            COMMAND ${CMAKE_COMMAND}
                -DDATAGEN=$<TARGET_FILE:nosp_datagen>
                -DWORK=${CMAKE_CURRENT_BINARY_DIR}/datagen_smoke_guard
                -P ${CMAKE_CURRENT_SOURCE_DIR}/tests/lint/datagen_smoke_guard.cmake
            WORKING_DIRECTORY ${CMAKE_CURRENT_SOURCE_DIR})
    endif()
endif()

# neural-index-real-predictor: nosp_instance_label writes the .nospinst labels
# (bunny instances x flythrough poses x the 153 axis candidates).
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/InstanceLabelMain.cpp")
    add_executable(nosp_instance_label src/tools/InstanceLabelMain.cpp)
    target_link_libraries(nosp_instance_label PRIVATE nosp_core)
endif()

# collection-campaign-runner (stage 1): nosp_collect = meshes x categories over
# one shared pose-direction set, per-mesh datasets + campaign.json, resume.
# Same collector sources as nosp_datagen so a one-mesh campaign is byte-identical
# to `nosp_datagen --poses <the campaign's pose csv>`.
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/CollectMain.cpp")
    add_executable(nosp_collect
        src/tools/CollectMain.cpp
        src/tools/MeshCatalog.cpp
        src/tools/CampaignWinners.cpp
        src/spatial/FamilyCompare.cpp
        src/spatial/BatchDataCollector.cpp
        src/camera/OrbitTrajectory.cpp
        src/spatial/FamilyDatasetFile.cpp
        src/spatial/DatasetProvenance.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/spatial/SplitFamily.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/OrbitRig.cpp
        src/camera/ViewpointMetricProfiler.cpp
        ${NOSP_MESH_ASSET_SOURCES}
    )
    target_include_directories(nosp_collect PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_collect SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_collect PRIVATE raylib)
    if(WIN32)
        target_link_libraries(nosp_collect PRIVATE winmm)
    endif()
    if(NOSP_BUILD_TESTS)
        add_test(NAME collect_campaign
            COMMAND "${CMAKE_COMMAND}" "-DCOLLECT=$<TARGET_FILE:nosp_collect>" "-DDATAGEN=$<TARGET_FILE:nosp_datagen>"
                    "-DOUT=${CMAKE_BINARY_DIR}/collect_campaign" "-DREPO=${CMAKE_SOURCE_DIR}"
                    -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/collect_campaign.cmake")
        set_tests_properties(collect_campaign PROPERTIES TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_hier_datagen CLI (recursive-node-wise-predictor, CONTRACT.md §2.3): build
# NOSPHIE v1 label trees headless and single-threaded, plus the committed
# cross-language fixture. Own main() in tools/bench/, outside the core glob.
# Guarded on its source existing so a partially landed checkout still configures.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/hier_datagen.cpp")
    add_executable(nosp_hier_datagen
        tools/bench/hier_datagen.cpp
        src/spatial/HierarchicalLabeler.cpp
        src/spatial/BatchDataCollector.cpp
        ${_nosp_pred_eval_sources}
    )
    target_include_directories(nosp_hier_datagen PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_hier_datagen SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_hier_datagen PRIVATE raylib)
    if(WIN32)
        target_link_libraries(nosp_hier_datagen PRIVATE winmm)
    endif()
    if(NOSP_BUILD_TESTS)
        # hier-datagen-threading: --threads N output is byte-identical to --threads 1.
        add_test(NAME hier_datagen_threads
            COMMAND "${CMAKE_COMMAND}" "-DHIER=$<TARGET_FILE:nosp_hier_datagen>" "-DOUT=${CMAKE_BINARY_DIR}/hier_threads"
                    -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/hier_datagen_threads.cmake")
        set_tests_properties(hier_datagen_threads PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_greedy_joint_check (greedy-vs-joint-check): depth-2 greedy label tree against
# the exact joint search. Lives outside the core glob, so nosp_core is untouched.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/greedy_joint_check.cpp")
    add_executable(nosp_greedy_joint_check tools/bench/greedy_joint_check.cpp)
    target_link_libraries(nosp_greedy_joint_check PRIVATE nosp_core)
    if(NOSP_BUILD_TESTS)
        add_executable(nosp_greedy_joint_tests tests/spatial/test_greedy_joint_check.cpp)
        target_include_directories(nosp_greedy_joint_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tools/bench)
        target_link_libraries(nosp_greedy_joint_tests PRIVATE nosp_core)
        add_test(NAME greedy_joint_check COMMAND nosp_greedy_joint_tests)
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_pca_baseline_row (baseline-rows): the PCA-median split on a dataset's own views.
# Lives outside the core glob, so nosp_core is untouched.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/pca_baseline_row.cpp")
    add_executable(nosp_pca_baseline_row tools/bench/pca_baseline_row.cpp)
    target_link_libraries(nosp_pca_baseline_row PRIVATE nosp_core)
    if(NOSP_BUILD_TESTS)
        add_executable(nosp_pca_baseline_tests tests/spatial/test_pca_baseline_row.cpp)
        target_include_directories(nosp_pca_baseline_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tools/bench)
        target_link_libraries(nosp_pca_baseline_tests PRIVATE nosp_core)
        add_test(NAME pca_baseline_row COMMAND nosp_pca_baseline_tests)
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_cache_blend_compare (cache-interpolation-and-hysteresis): nearest-cell against
# blended cache lookup. Lives outside the core glob, so nosp_core is untouched. The
# tool runs a model, so it needs ONNX Runtime; the table and its test do not.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/cache_blend_compare.cpp")
    if(NOSP_HAVE_ONNXRUNTIME)
        add_executable(nosp_cache_blend_compare tools/bench/cache_blend_compare.cpp)
        target_link_libraries(nosp_cache_blend_compare PRIVATE nosp_core)
    endif()
    if(NOSP_BUILD_TESTS)
        add_executable(nosp_cache_blend_core_tests tests/neural/test_cache_blend_core.cpp tests/NoAllocTestHarness.cpp)
        target_include_directories(nosp_cache_blend_core_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tools/bench)
        target_link_libraries(nosp_cache_blend_core_tests PRIVATE nosp_core)
        add_test(NAME cache_blend_core COMMAND nosp_cache_blend_core_tests)
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_occ_axis_compare (view-aligned-occlusion-measurement): S_ff and P of the
# camera-forward cut against world-axis cuts. Outside the core glob: nosp_core untouched.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/occ_axis_compare.cpp")
    add_executable(nosp_occ_axis_compare tools/bench/occ_axis_compare.cpp)
    target_link_libraries(nosp_occ_axis_compare PRIVATE nosp_core)
    if(NOSP_BUILD_TESTS)
        add_executable(nosp_occ_axis_tests tests/spatial/test_occ_axis_compare.cpp)
        target_include_directories(nosp_occ_axis_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tools/bench)
        target_link_libraries(nosp_occ_axis_tests PRIVATE nosp_core)
        add_test(NAME occ_axis_compare COMMAND nosp_occ_axis_tests)
    endif()
endif()

# -----------------------------------------------------------------------------
# raylib-instanced-renderer: 100k instances against real backend queries. Links
# nosp_core for the backends; a test only, so nosp_core is untouched.
# -----------------------------------------------------------------------------
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/test_instanced_100k_backends.cpp")
    add_executable(nosp_instanced_100k_backends_tests tests/render/test_instanced_100k_backends.cpp)
    target_link_libraries(nosp_instanced_100k_backends_tests PRIVATE nosp_core)
    add_test(NAME instanced_100k_backends COMMAND nosp_instanced_100k_backends_tests)
endif()

# -----------------------------------------------------------------------------
# Runnable winners, step 2 (plan_app_runnable_winners.md): the scene winners' scene, the engine port of
# idea 79's group builder checked against idea 79's original source (compiled into THIS test only, read
# only; the engine never depends on playground/), and the plain pipeline's frustum vs idea 171's.
# -----------------------------------------------------------------------------
set(_nosp_x79_src "${CMAKE_CURRENT_SOURCE_DIR}/playground/79_view_culled_imposter_buckets/cpp/src")
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/scene/test_winner_scene.cpp"
   AND EXISTS "${_nosp_x79_src}/x79_groups.cpp")
    add_executable(nosp_winner_scene_tests
        tests/scene/test_winner_scene.cpp
        ${_nosp_x79_src}/x79_topology.cpp
        ${_nosp_x79_src}/x79_groups.cpp
    )
    target_include_directories(nosp_winner_scene_tests PRIVATE ${_nosp_x79_src})
    target_link_libraries(nosp_winner_scene_tests PRIVATE nosp_core)
    add_test(NAME winner_scene COMMAND nosp_winner_scene_tests)
endif()

# The interactive mode's session guard (item 260, todo app-interactive-guard-recorded): sessions are read only from
# %LOCALAPPDATA%/NOSP/sessions; a root anywhere else, or a file name escaping the session, is refused. CPU only.
if(NOSP_BUILD_TESTS)
    add_executable(nosp_dataroot_session_tests ${CMAKE_CURRENT_SOURCE_DIR}/tests/features/test_dataroot_sessions.cpp)
    target_link_libraries(nosp_dataroot_session_tests PRIVATE nosp_core)
    add_test(NAME dataroot_sessions COMMAND nosp_dataroot_session_tests)
    set_tests_properties(dataroot_sessions PROPERTIES TIMEOUT 60 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    # The running screen's free camera: yaw wraps past 360 degrees, pitch stops at +-89 (header-only maths, no window).
    add_executable(nosp_fly_camera_tests ${CMAKE_CURRENT_SOURCE_DIR}/tests/ui/test_fly_camera.cpp)
    target_include_directories(nosp_fly_camera_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_link_libraries(nosp_fly_camera_tests PRIVATE raylib)
    add_test(NAME fly_camera COMMAND nosp_fly_camera_tests)
    set_tests_properties(fly_camera PROPERTIES TIMEOUT 30)
endif()

# -----------------------------------------------------------------------------
# Same-answers checks of the ported winners (owner decision item 240, todo same-answers-ctest): every check in
# tests/features/ is a ctest with label "winners". Label "gpu": needs a display / GL window (this machine has one).
# Label "slow": over ~3 minutes (none). Two kinds:
#   (a) a check executable of its own: exit 0 = same answers;
#   (b) a load-time check of nosp_app.exe, run with the feature's environment variable: passes on the check's own
#       success line, fails on its failure line (or on a missing line). 75 has no pass/fail of its own, so
#       tests/features/check_75_same_answers.cmake reads its numbers back.
# Not registered: 125 (NOSP_LIVE125_DECISIONS only writes a decisions log; it has no same-answers check).
# 169 and 171 compare their decisions with tracked references in tests/features/data/ (ref_169_s40_seed1337.txt,
# ref_171_s40_mix1.txt; NOSP_REF_169 / NOSP_REF_171 override the path): exit 1 on any difference.
# -----------------------------------------------------------------------------
if(NOSP_BUILD_TESTS)
    set(_nosp_wf "${CMAKE_CURRENT_SOURCE_DIR}/tests/features")

    add_executable(nosp_check_168 ${_nosp_wf}/check_stored_table_168.cpp)
    add_executable(nosp_check_174 ${_nosp_wf}/check_gpu_bins_174.cpp)
    add_executable(nosp_check_14 ${_nosp_wf}/check_structure_choice_14.cpp)
    add_executable(nosp_check_157 ${_nosp_wf}/same_answers_157.cpp)
    add_executable(nosp_check_175 ${_nosp_wf}/same_answers_175.cpp)
    add_executable(nosp_check_169 ${_nosp_wf}/test_sun_shadow_169.cpp)
    add_executable(nosp_check_171 ${_nosp_wf}/SameAnswers171.cpp)
    # Batch 3 (2026-11-27): same-answers checks of the ports of 180 (feature 149's mode), 183, 212 and 205
    add_executable(nosp_check_180 ${_nosp_wf}/same_answers_180.cpp)
    add_executable(nosp_check_183 ${_nosp_wf}/same_answers_183.cpp)
    add_executable(nosp_check_212 ${_nosp_wf}/same_answers_212.cpp)
    add_executable(nosp_check_205 ${_nosp_wf}/same_answers_205.cpp)
    # Batch 5 (2026-11-30): same-answers check of the port of the splat winners 232 and 231 (one executable, two tests)
    add_executable(nosp_check_232 ${_nosp_wf}/same_answers_232.cpp)
    foreach(_t nosp_check_168 nosp_check_174 nosp_check_14 nosp_check_157 nosp_check_175 nosp_check_169 nosp_check_171
               nosp_check_180 nosp_check_183 nosp_check_212 nosp_check_205 nosp_check_232)
        target_link_libraries(${_t} PRIVATE nosp_core)
    endforeach()

    # (a) standalone checks. CTest runs them from the repository root (they resolve the winner's data from there).
    add_test(NAME winners_168_stored_table COMMAND nosp_check_168 S40 mix_1)
    set_tests_properties(winners_168_stored_table PROPERTIES LABELS "winners" TIMEOUT 600
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    add_test(NAME winners_174_gpu_bins COMMAND nosp_check_174 S40 mix_1)
    set_tests_properties(winners_174_gpu_bins PROPERTIES LABELS "winners" TIMEOUT 600
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    add_test(NAME winners_14_structure_choice COMMAND nosp_check_14)
    set_tests_properties(winners_14_structure_choice PROPERTIES LABELS "winners" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    add_test(NAME winners_157_grid_classifier COMMAND nosp_check_157)
    set_tests_properties(winners_157_grid_classifier PROPERTIES LABELS "winners" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    add_test(NAME winners_175_combined COMMAND nosp_check_175 S40 mix_1 300)
    set_tests_properties(winners_175_combined PROPERTIES LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    add_test(NAME winners_169_sun_shadow COMMAND nosp_check_169 S40 222.3910 51.3306
        "${CMAKE_BINARY_DIR}/tests/winners_169_sun_shadow_S40.txt")
    set_tests_properties(winners_169_sun_shadow PROPERTIES LABELS "winners" TIMEOUT 600
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    add_test(NAME winners_171_visibility_cache COMMAND nosp_check_171 S40 mix_1 32)
    set_tests_properties(winners_171_visibility_cache PROPERTIES LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    # Batch 3 (2026-11-27): the four ports. 180 is host only (its recorded eyes), 205 is CPU only (the run root is the
    # repository), 183 and 212 draw (GL, hidden window).
    add_test(NAME winners_180_two_layer COMMAND nosp_check_180)
    set_tests_properties(winners_180_two_layer PROPERTIES LABELS "winners" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    add_test(NAME winners_183_curved_field COMMAND nosp_check_183)
    set_tests_properties(winners_183_curved_field PROPERTIES LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    add_test(NAME winners_212_shared_batch COMMAND nosp_check_212 S160)
    set_tests_properties(winners_212_shared_batch PROPERTIES LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    add_test(NAME winners_205_growth_rule COMMAND nosp_check_205 .)
    set_tests_properties(winners_205_growth_rule PROPERTIES LABELS "winners" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

    # Batch 5 (2026-11-30): the splat winners, CPU only. Exit 77 = the full bonsai scene is not on disk (skipped).
    add_test(NAME winners_232_splat_cells COMMAND nosp_check_232 232)
    set_tests_properties(winners_232_splat_cells PROPERTIES LABELS "winners" TIMEOUT 600 SKIP_RETURN_CODE 77
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    add_test(NAME winners_231_splat_onion COMMAND nosp_check_232 231)
    set_tests_properties(winners_231_splat_onion PROPERTIES LABELS "winners" TIMEOUT 600 SKIP_RETURN_CODE 77
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    add_test(NAME winners_238_splat_cells_28db COMMAND nosp_check_232 238)
    set_tests_properties(winners_238_splat_cells_28db PROPERTIES LABELS "winners" TIMEOUT 600 SKIP_RETURN_CODE 77
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

    # (b) load-time checks run through nosp_app.exe. PASS = the check's success line; FAIL = its failure line.
    # Every run uses --winners S10 --smoke 5 (the check runs in Load; the smoke frames only end the run).
    add_test(NAME winners_145_mesh_table COMMAND nosp_app --winners S10 --feature 145 --smoke 5)
    set_tests_properties(winners_145_mesh_table PROPERTIES LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" ENVIRONMENT "NOSP_MESH145_SELFCHECK=1"
        PASS_REGULAR_EXPRESSION "145/147 same answers: PASS"
        FAIL_REGULAR_EXPRESSION "145/147 same answers: DIFFER")

    add_test(NAME winners_146_caster_table COMMAND nosp_app --winners S10 --feature 146 --smoke 5)
    set_tests_properties(winners_146_caster_table PROPERTIES LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" ENVIRONMENT "NOSP_CHECK_146=1"
        PASS_REGULAR_EXPRESSION "146 same answers: 0 differing entries"
        FAIL_REGULAR_EXPRESSION "146 same answers: [1-9][0-9]* differing entries")

    add_test(NAME winners_149_gpu_visibility COMMAND nosp_app --winners S10 --feature 149 --smoke 5)
    set_tests_properties(winners_149_gpu_visibility PROPERTIES LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" ENVIRONMENT "NOSP_149_SAME_ANSWERS=1"
        PASS_REGULAR_EXPRESSION "149 same answers ok"
        FAIL_REGULAR_EXPRESSION "149 same answers FAILED")

    add_test(NAME winners_164_tiled_lights COMMAND nosp_app --winners S10 --feature 164 --smoke 5)
    set_tests_properties(winners_164_tiled_lights PROPERTIES LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" ENVIRONMENT "NOSP_164_CHECK=1"
        PASS_REGULAR_EXPRESSION "164 same answers, [1-9][0-9]* views.*hit differences 0, hit key differences 0, list pair/hash differences 0, binned baseline differences 0"
        FAIL_REGULAR_EXPRESSION "164 same answers: |differences [1-9]")

    add_test(NAME winners_09_node_wise COMMAND nosp_app --winners S10 --feature 09 --smoke 5)
    set_tests_properties(winners_09_node_wise PROPERTIES LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" ENVIRONMENT "NOSP_NODEWISE_CHECK=1"
        PASS_REGULAR_EXPRESSION "same-answers 09 \\(seed 1337\\): views checked [1-9][0-9]*, cost differences 0,"
        FAIL_REGULAR_EXPRESSION "same-answers check|cost differences [1-9]|the model step failed")

    # 47's ported tree differs slightly from the winner's on all 60 views (pooled 1.0053 vs 1.0111): a known
    # gap of the APP's port, recorded and not chased (owner, decisions item 240: the app is a demo; the winner
    # is proven by its playground run). The test stays, DISABLED, so ctest lists it as "Not Run (Disabled)"
    # instead of hiding the difference; re-enable it if 47's port is ever fixed.
    add_test(NAME winners_47_hybrid_split COMMAND nosp_app --winners S10 --feature 47 --smoke 5)
    set_tests_properties(winners_47_hybrid_split PROPERTIES DISABLED TRUE LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" ENVIRONMENT "NOSP_NODEWISE_CHECK=1"
        PASS_REGULAR_EXPRESSION "same-answers 47 \\(seed 1337 H1 csv\\): views checked [1-9][0-9]*, cost differences 0,"
        FAIL_REGULAR_EXPRESSION "same-answers check 47|cost differences [1-9]|DIFFERENT|the model step failed")

    # 56: its check runs in Load unconditionally and fails the load (no environment variable).
    add_test(NAME winners_56_split_classifier COMMAND nosp_app --winners S10 --feature 56 --smoke 5)
    set_tests_properties(winners_56_split_classifier PROPERTIES LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}"
        PASS_REGULAR_EXPRESSION "56 \\+ 62: [1-9][0-9]* views"
        FAIL_REGULAR_EXPRESSION "the check failed")

    # 75: its check runs in Load unconditionally and prints its counts; the driver script compares them.
    add_test(NAME winners_75_root_split COMMAND "${CMAKE_COMMAND}" "-DNOSP_APP=$<TARGET_FILE:nosp_app>"
        -P "${_nosp_wf}/check_75_same_answers.cmake")
    set_tests_properties(winners_75_root_split PROPERTIES LABELS "winners;gpu" TIMEOUT 900
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

# -----------------------------------------------------------------------------
# nosp_instance_oracle_bench (oracle-predictor-and-benchmark): reads a .nospinst and
# runs the oracle with the other backends. Outside the core glob: nosp_core untouched.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/instance_oracle_bench.cpp")
    add_executable(nosp_instance_oracle_bench tools/bench/instance_oracle_bench.cpp)
    target_link_libraries(nosp_instance_oracle_bench PRIVATE nosp_core)
    if(NOSP_BUILD_TESTS)
        add_executable(nosp_instance_oracle_core_tests tests/spatial/test_instance_oracle_core.cpp)
        target_include_directories(nosp_instance_oracle_core_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/tools/bench)
        target_link_libraries(nosp_instance_oracle_core_tests PRIVATE nosp_core)
        add_test(NAME instance_oracle_core COMMAND nosp_instance_oracle_core_tests)
    endif()
endif()

# -----------------------------------------------------------------------------
# obvh-mode-hardening: RefittingPCAIndex is header-only and no core source includes it,
# so nosp_core is untouched. Links nosp_core for PCAOrientedIndex and BruteForceIndex.
# -----------------------------------------------------------------------------
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_refitting_pca_index.cpp")
    add_executable(nosp_refitting_pca_tests tests/spatial/test_refitting_pca_index.cpp tests/NoAllocTestHarness.cpp)
    target_link_libraries(nosp_refitting_pca_tests PRIVATE nosp_core)
    add_test(NAME refitting_pca_index COMMAND nosp_refitting_pca_tests)
endif()

# -----------------------------------------------------------------------------
# nosp_recursive_eval CLI (recursive-node-wise-predictor, CONTRACT.md §3.6):
# per-view measured depth-L vs depth-B costs, one JSON object per line. Adds the
# recursive predictor TU and, when available, links ONNX Runtime.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/recursive_eval.cpp")
    add_executable(nosp_recursive_eval
        tools/bench/recursive_eval.cpp
        src/neural/RecursivePredictor.cpp
        src/spatial/HierarchicalDatasetExporter.cpp
        src/spatial/HierarchicalLabeler.cpp
        src/spatial/SplitFamily.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/camera/ViewpointMetricProfiler.cpp
        ${NOSP_MESH_ASSET_SOURCES}
    )
    target_include_directories(nosp_recursive_eval PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_recursive_eval SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_recursive_eval PRIVATE raylib)
    if(NOSP_HAVE_ONNXRUNTIME)
        target_link_libraries(nosp_recursive_eval PRIVATE onnxruntime)
        target_compile_definitions(nosp_recursive_eval PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
    endif()
    if(WIN32)
        target_link_libraries(nosp_recursive_eval PRIVATE winmm)
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_partitioner_gradient CLI (partitioner-gradient, Gate 1): collect the
# per-(pose, cell, slot) counts for one cell-layout variant and run the Gate 1
# tournament over collected directories. Own main() in src/tools/, outside the
# core glob. Guarded on its sources existing so a partially landed checkout
# still configures.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/PartitionerGradientMain.cpp"
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/PartitionerGradientLabeler.cpp"
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/GradientTournament.cpp")
    add_executable(nosp_partitioner_gradient
        src/tools/PartitionerGradientMain.cpp
        src/spatial/PartitionerGradientLabeler.cpp
        src/spatial/GradientTournament.cpp
        src/spatial/PartitionerBucket.cpp
        # --pairs (records v2) and --depth-audit (Gate D): partitioner-gradient-algorithm-depth.
        src/spatial/DepthLadder.cpp
        src/spatial/DepthAudit.cpp
        src/spatial/GradientCellLayout.cpp
        src/spatial/MeshChunkLayout.cpp
        src/spatial/FrustumCellLayout.cpp
        src/spatial/StructureExporters.cpp
        src/spatial/CountedTree.cpp
        src/spatial/CountedFrustumQuery.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/PartitionConfigSchema.cpp
        src/spatial/BruteForceIndex.cpp
        src/spatial/PCAOrientedIndex.cpp
        src/camera/OrbitRig.cpp
        src/render/FrustumExtractor.cpp
        ${NOSP_MESH_ASSET_SOURCES}
    )
    target_include_directories(nosp_partitioner_gradient PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_partitioner_gradient SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_partitioner_gradient PRIVATE raylib)
endif()

# nosp_cost_calibration (oracle-integrity `cost-weight-sensitivity-and-calibration`):
# times the partitioner-gradient kernels on idea 10's bunny setup and fits the
# Ci/Ct and Co/Cn cost weights. A timing tool: refuses to run on battery.
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/CostCalibrationMain.cpp")
    add_executable(nosp_cost_calibration
        src/tools/CostCalibrationMain.cpp
        src/tools/PowerStatusWin.cpp
        src/spatial/PartitionerGradientLabeler.cpp
        src/spatial/PartitionerBucket.cpp
        src/spatial/GradientCellLayout.cpp
        src/spatial/StructureExporters.cpp
        src/spatial/CountedTree.cpp
        src/spatial/CountedFrustumQuery.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/PartitionConfigSchema.cpp
        src/spatial/BruteForceIndex.cpp
        src/spatial/PCAOrientedIndex.cpp
        src/camera/OrbitRig.cpp
        src/render/FrustumExtractor.cpp
        ${NOSP_MESH_ASSET_SOURCES}
    )
    target_include_directories(nosp_cost_calibration PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_cost_calibration SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_cost_calibration PRIVATE raylib)
endif()

# nosp_validity_heatmap CLI (plan plane-validity-radius-heatmap, Stage 2 item 3)
# Output directory is bin/ (set above). Measures per-anchor validity radii and
# writes the .nospvrm map. Not part of the core glob (src/tools/ is not globbed).
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/ValidityHeatmapMain.cpp")
add_executable(nosp_validity_heatmap
    src/tools/ValidityHeatmapMain.cpp
    src/spatial/PlaneRetentionProbe.cpp
    src/spatial/SplitFamily.cpp
    src/spatial/OptimalSliceEvaluator.cpp
    src/camera/NeighborhoodSampler.cpp
    src/camera/OrbitRig.cpp
    src/neural/ValidityRadiusMap.cpp
    src/spatial/SplitConstrainedBuilder.cpp
    src/spatial/MeshSplitter.cpp
    src/spatial/TraversalKernel.cpp
    src/spatial/ViewAlignedSplitter.cpp
    src/camera/ViewpointMetricProfiler.cpp
    ${NOSP_MESH_ASSET_SOURCES}
)
target_include_directories(nosp_validity_heatmap PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)
target_include_directories(nosp_validity_heatmap SYSTEM PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/external
)
target_link_libraries(nosp_validity_heatmap PRIVATE raylib)
if(WIN32)
    target_link_libraries(nosp_validity_heatmap PRIVATE winmm)
endif()
if(NOSP_BUILD_TESTS)
    add_test(NAME validity_heatmap_smoke
        COMMAND nosp_validity_heatmap --out ${CMAKE_BINARY_DIR}/validity_heatmap_smoke
                --smoke --anchors 4 --rays 16)
    set_tests_properties(validity_heatmap_smoke PROPERTIES LABELS smoke)

    # Full neighborhood on Stanford Bunny (1 anchor, 252 neighbors, with view-depth)
    add_test(NAME validity_heatmap_bunny_integration
        COMMAND nosp_validity_heatmap --out ${CMAKE_BINARY_DIR}/validity_heatmap_bunny
                --mesh bunny --anchors 1 --rays 16 --threads 4)
    set_tests_properties(validity_heatmap_bunny_integration PROPERTIES LABELS verify)
endif()

# -----------------------------------------------------------------------------
endif()

# -----------------------------------------------------------------------------
# nosp_operational_benchmark CLI (plan onion-operational-inference-layer, Phase 0):
# replays scripted camera paths, scores every frame against the oracle, and
# reports per-gate rho / skip / switch telemetry. Own main() in src/tools/.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/OperationalLayerBenchmark.cpp")
    add_executable(nosp_operational_benchmark
        src/tools/OperationalLayerBenchmark.cpp
        src/camera/CameraPathScript.cpp
        src/neural/PredictionCache.cpp
        src/spatial/PlaneRetentionProbe.cpp
        src/spatial/SplitFamily.cpp
        src/spatial/OptimalSliceEvaluator.cpp
        src/camera/NeighborhoodSampler.cpp
        src/camera/OrbitRig.cpp
        src/neural/ValidityRadiusMap.cpp
        src/spatial/SplitConstrainedBuilder.cpp
        src/spatial/MeshSplitter.cpp
        src/spatial/TraversalKernel.cpp
        src/spatial/ViewAlignedSplitter.cpp
        src/camera/ViewpointMetricProfiler.cpp
        ${NOSP_MESH_ASSET_SOURCES}
    )
    target_include_directories(nosp_operational_benchmark PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_operational_benchmark SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_operational_benchmark PRIVATE raylib)
    if(WIN32)
        target_link_libraries(nosp_operational_benchmark PRIVATE winmm)
    endif()
    if(NOSP_BUILD_TESTS)
        add_test(NAME operational_benchmark_smoke
            COMMAND nosp_operational_benchmark --out ${CMAKE_BINARY_DIR}/operational_benchmark_smoke
                    --smoke --rays 16 --duration 1)
        set_tests_properties(operational_benchmark_smoke PROPERTIES LABELS smoke)
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_knn_confidence CLI (knn-confidence-gate, playground idea 29): kNN
# signals, calibrated held-out re-scoring and path replay. Own main() in src/tools/.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/KnnConfidenceMain.cpp")
    add_executable(nosp_knn_confidence
        src/tools/KnnConfidenceMain.cpp
        src/neural/KnnConfidenceGate.cpp
        src/neural/PoseKnnIndex.cpp
        src/neural/ValidityRadiusMap.cpp
        src/spatial/PlaneRetentionProbe.cpp
        src/spatial/DatasetVerifier.cpp
        src/spatial/BatchDataCollector.cpp
        src/camera/CameraPathScript.cpp
        src/camera/NeighborhoodSampler.cpp
        ${_nosp_pred_eval_sources}
    )
    target_include_directories(nosp_knn_confidence PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_knn_confidence SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_knn_confidence PRIVATE raylib)
    if(WIN32)
        target_link_libraries(nosp_knn_confidence PRIVATE winmm)
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_knn_warm_start CLI (knn-warm-start-split-search, playground idea 28): kNN
# candidate windows scored by OptimalSliceEvaluator::EvaluateMasked. Own main().
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/KnnWarmStartMain.cpp")
    add_executable(nosp_knn_warm_start
        src/tools/KnnWarmStartMain.cpp
        src/neural/PoseKnnIndex.cpp
        src/spatial/CandidateWindow.cpp
        src/spatial/PlaneRetentionProbe.cpp
        src/spatial/DatasetVerifier.cpp
        src/spatial/BatchDataCollector.cpp
        src/camera/NeighborhoodSampler.cpp
        ${_nosp_pred_eval_sources}
    )
    target_include_directories(nosp_knn_warm_start PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_knn_warm_start SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_knn_warm_start PRIVATE raylib)
    if(WIN32)
        target_link_libraries(nosp_knn_warm_start PRIVATE winmm)
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_knn_prototype CLI (onion-knn-prototype-solver, playground idea 32):
# lossless condensing to .nospknn, calibrated held-out re-scoring, path replay
# and Lookup latency. Own main() in src/tools/.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/KnnPrototypeMain.cpp"
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/neural/KnnPrototypeSolver.cpp"
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/PlaneBinCodec.cpp"
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/OutcomeCondenser.cpp")
    add_executable(nosp_knn_prototype
        src/tools/KnnPrototypeMain.cpp
        src/neural/KnnPrototypeSolver.cpp
        src/neural/KnnConfidenceGate.cpp
        src/neural/PoseKnnIndex.cpp
        src/neural/ValidityRadiusMap.cpp
        src/spatial/PlaneBinCodec.cpp
        src/spatial/OutcomeCondenser.cpp
        src/spatial/OutcomeSimilarity.cpp
        src/spatial/PlaneRetentionProbe.cpp
        src/spatial/DatasetVerifier.cpp
        src/spatial/BatchDataCollector.cpp
        src/camera/CameraPathScript.cpp
        src/camera/NeighborhoodSampler.cpp
        ${_nosp_pred_eval_sources}
    )
    target_include_directories(nosp_knn_prototype PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_knn_prototype SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_knn_prototype PRIVATE raylib)
    if(WIN32)
        target_link_libraries(nosp_knn_prototype PRIVATE winmm)
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_headroom_audit CLI (headroom-ceiling-precheck): measure the learnable
# headroom of a dataset before any training. Exit 0 LEARNABLE, 5 NOTHING TO
# LEARN. Own main() in src/tools/ (outside the core glob).
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/HeadroomAuditMain.cpp")
    add_executable(nosp_headroom_audit
        src/tools/HeadroomAuditMain.cpp
        src/spatial/HeadroomAudit.cpp
        src/spatial/DatasetProvenance.cpp
        # `--depthplane` branch (idea 08, Model 3): the depth-BUDGET audit. Added
        # here rather than as a separate CLI because the flat and depth-plane
        # audits answer sibling questions and share the same exit-code contract
        # (0 LEARNABLE / 5 NOTHING TO LEARN) that the pipeline orchestrator
        # already understands. The flat path is untouched and stays bit-identical.
        src/spatial/DepthPlaneAudit.cpp
        src/spatial/DepthPlaneDatasetFile.cpp
        # `--framing --mesh PATH`: per-view framing fraction needs the mesh loader.
        ${NOSP_MESH_ASSET_SOURCES}
    )
    target_compile_definitions(nosp_headroom_audit PRIVATE NOSP_HEADROOM_AUDIT_WITH_MESH)
    target_include_directories(nosp_headroom_audit PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_headroom_audit SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_headroom_audit PRIVATE raylib)
    if(NOSP_BUILD_TESTS)
        add_executable(nosp_headroom_audit_tests
            tests/spatial/test_headroom_audit.cpp
            src/spatial/HeadroomAudit.cpp
            ${NOSP_MESH_ASSET_SOURCES}
        )
        target_include_directories(nosp_headroom_audit_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_headroom_audit_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_headroom_audit_tests PRIVATE raylib)
        add_dependencies(nosp_headroom_audit_tests nosp_headroom_audit)
        target_compile_definitions(nosp_headroom_audit_tests PRIVATE NOSP_HEADROOM_AUDIT_EXPECTED=1)
        add_test(NAME headroom_audit COMMAND nosp_headroom_audit_tests)
    endif()
endif()

# -----------------------------------------------------------------------------
# knn-cross-mesh-transfer (playground idea 31, plan_knn_cross_mesh_transfer.md):
# nosp_knn_cross_mesh (descriptor + LOMO transfer) and the MeshDescriptor tests.
# The tool also needs the shared PoseKnnIndex.cpp (owned by knn-confidence-gate),
# so it is only declared once that TU exists.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/MeshDescriptor.cpp")
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/KnnCrossMeshMain.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/neural/PoseKnnIndex.cpp")
        add_executable(nosp_knn_cross_mesh
            src/tools/KnnCrossMeshMain.cpp
            src/spatial/MeshDescriptor.cpp
            src/neural/PoseKnnIndex.cpp
            ${NOSP_MESH_ASSET_SOURCES}
        )
        target_include_directories(nosp_knn_cross_mesh PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_knn_cross_mesh SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_knn_cross_mesh PRIVATE raylib)
    endif()
    if(NOSP_BUILD_TESTS)
        add_executable(nosp_mesh_descriptor_tests
            tests/spatial/test_mesh_descriptor.cpp
            src/spatial/MeshDescriptor.cpp
            ${NOSP_MESH_ASSET_SOURCES}
        )
        target_include_directories(nosp_mesh_descriptor_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_mesh_descriptor_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_mesh_descriptor_tests PRIVATE raylib)
        add_test(NAME mesh_descriptor COMMAND nosp_mesh_descriptor_tests)
    endif()
endif()

# -----------------------------------------------------------------------------
# depth-and-plane-predictor (idea 08, "Model 3"): per-view split-depth budget +
# per-node split planes.
#
# The library TUs (src/spatial/DepthPlaneLabeler.cpp, DepthPlaneDatasetFile.cpp,
# DepthPlaneAudit.cpp, src/neural/DepthPlanePredictor.cpp) need no registration:
# the file(GLOB_RECURSE NOSP_CORE_SOURCES ...) above picks them up automatically,
# so nosp_app and the rest of the engine build them without a line here. Only the
# separate entry points and the per-target test executables are declared, and
# every block is guarded so a partially-landed workstream cannot break
# configuration for the whole repository.
#
# NOSP_DEPTHPLANE_SOURCES is an EXPLICIT TU list, deliberately, rather than
# ${NOSP_CORE_SOURCES}. These targets need a closed, minimal dependency set (the
# labeler, the evaluator it delegates to, the splitter, the traversal kernel, the
# orbit rig and the mesh asset loader). Linking the whole core glob would make
# their buildability depend on every UNRELATED translation unit in src/camera,
# src/spatial, src/neural, src/render and src/benchmark -- so a half-finished TU
# in any other workstream (several are developed in parallel in this repository)
# would break them for reasons that have nothing to do with Model 3. That is an
# OBSERVED failure mode here, not a hypothetical: an in-flight
# src/neural/RecursivePredictor.cpp broke this tool's build until this list
# replaced the glob.
#
# The cost is that a new dependency must be added here by hand. That is the
# intended trade: an unrelated in-flight edit causing a build break is silent and
# confusing, while a missing TU is a link error that names the symbol.
# -----------------------------------------------------------------------------
set(NOSP_DEPTHPLANE_SOURCES
    src/spatial/DepthPlaneLabeler.cpp
    src/spatial/DepthPlaneDatasetFile.cpp
    src/spatial/DepthPlaneAudit.cpp
    src/spatial/HierarchicalLabeler.cpp
    src/spatial/SplitFamily.cpp
    src/spatial/OptimalSliceEvaluator.cpp
    src/spatial/ViewAlignedSplitter.cpp
    src/spatial/SplitConstrainedBuilder.cpp
    src/spatial/MeshSplitter.cpp
    src/spatial/TraversalKernel.cpp
    src/spatial/DatasetProvenance.cpp
    src/camera/OrbitRig.cpp
    src/camera/ViewpointMetricProfiler.cpp
    src/render/MeshAsset.cpp
)

if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/DepthPlaneDatagenMain.cpp")
    add_executable(nosp_depthplane_datagen
        src/tools/DepthPlaneDatagenMain.cpp
        ${NOSP_DEPTHPLANE_SOURCES}
    )
    target_include_directories(nosp_depthplane_datagen PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_depthplane_datagen SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
        ${CMAKE_CURRENT_SOURCE_DIR}/external/raylib/src
    )
    target_link_libraries(nosp_depthplane_datagen PRIVATE raylib nosp_warnings)
    if(WIN32)
        target_link_libraries(nosp_depthplane_datagen PRIVATE winmm)
    endif()
endif()

if(NOSP_BUILD_TESTS)
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_depth_plane_labeler.cpp")
        add_executable(nosp_depthplane_label_tests
            tests/spatial/test_depth_plane_labeler.cpp
            ${NOSP_DEPTHPLANE_SOURCES}
        )
        target_include_directories(nosp_depthplane_label_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_depthplane_label_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_include_directories(nosp_depthplane_label_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external/raylib/src
        )
        target_link_libraries(nosp_depthplane_label_tests PRIVATE raylib)
        add_test(NAME depth_plane_labeler COMMAND nosp_depthplane_label_tests)
    endif()

    # nesting-guard-self-trips-on-split-tree-fallback: the builder's same-thread
    # nesting guard is debug-only, so this target undefines NDEBUG to keep the
    # assert live in every configuration (the test #errors if it is not).
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_build_nesting_guard.cpp")
        add_executable(nosp_build_nesting_guard_tests
            tests/spatial/test_build_nesting_guard.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/MeshSplitter.cpp
        )
        target_include_directories(nosp_build_nesting_guard_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_build_nesting_guard_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external/raylib/src
        )
        target_compile_options(nosp_build_nesting_guard_tests PRIVATE
            $<IF:$<CXX_COMPILER_ID:MSVC>,/UNDEBUG,-UNDEBUG>
        )
        target_link_libraries(nosp_build_nesting_guard_tests PRIVATE raylib nosp_warnings)
        add_test(NAME build_nesting_guard COMMAND nosp_build_nesting_guard_tests)
    endif()
    # nesting-guard-positive-proof: the red half. A deliberate nested build must trip the
    # guard's assert; the test passes only if the assert's own message is printed.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_build_nesting_guard_death.cpp")
        add_executable(nosp_build_nesting_guard_death
            tests/spatial/test_build_nesting_guard_death.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/MeshSplitter.cpp
        )
        target_include_directories(nosp_build_nesting_guard_death PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_build_nesting_guard_death SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external/raylib/src)
        target_compile_definitions(nosp_build_nesting_guard_death PRIVATE NOSP_NESTING_GUARD_DEATH_TEST)
        target_compile_options(nosp_build_nesting_guard_death PRIVATE
            $<IF:$<CXX_COMPILER_ID:MSVC>,/UNDEBUG,-UNDEBUG>)
        target_link_libraries(nosp_build_nesting_guard_death PRIVATE raylib nosp_warnings)
        add_test(NAME build_nesting_guard_death
            COMMAND ${CMAKE_COMMAND} -DEXE=$<TARGET_FILE:nosp_build_nesting_guard_death>
                    -DEXPECT=re-entrantly -P ${CMAKE_SOURCE_DIR}/cmake/scripts/expect_abort.cmake)
        set_tests_properties(build_nesting_guard_death PROPERTIES TIMEOUT 60)
    endif()

    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_depth_plane_predictor.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/neural/DepthPlanePredictor.cpp")
        # Model 3 runtime decoder (DepthPlanePredictor.cpp, 2026-10-16). With ONNX
        # Runtime the suite decodes a REAL exported Model 3 (fixture below: a real
        # .nospdp, 1-epoch training, export) and checks decode parity with Python,
        # refusals, zero allocation and oracle parity; without it, it checks the
        # predictor reports not-ready (no fallback).
        add_executable(nosp_depthplane_predictor_tests
            tests/neural/test_depth_plane_predictor.cpp
            tests/NoAllocTestHarness.cpp
            src/neural/DepthPlanePredictor.cpp
            src/neural/OnnxRuntimeBridge.cpp
            src/neural/DynamicPartitionController.cpp
            src/neural/PoseTensorEncoder.cpp
            src/neural/PredictionCache.cpp
            src/neural/SplitStabilizer.cpp
            src/spatial/UniformGridIndex.cpp
            src/spatial/BVHIndex.cpp
            ${NOSP_DEPTHPLANE_SOURCES}
        )
        target_include_directories(nosp_depthplane_predictor_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_depthplane_predictor_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
            ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src
            ${CMAKE_CURRENT_SOURCE_DIR}/external/raylib/src
        )
        target_link_libraries(nosp_depthplane_predictor_tests PRIVATE raylib)
        if(NOSP_HAVE_ONNXRUNTIME)
            target_link_libraries(nosp_depthplane_predictor_tests PRIVATE onnxruntime)
            target_compile_definitions(nosp_depthplane_predictor_tests PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
        endif()
        add_test(NAME depth_plane_predictor
            COMMAND nosp_depthplane_predictor_tests "${CMAKE_BINARY_DIR}/fixtures/m3")
        set_tests_properties(depth_plane_predictor PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
        nosp_register_onnx_test(depth_plane_predictor nosp_depthplane_predictor_tests)
        if(NOSP_HAVE_ONNXRUNTIME AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
           AND TARGET nosp_depthplane_datagen)
            add_test(NAME model3_fixture
                COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                        "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/make_model3_fixture.py"
                        --datagen "$<TARGET_FILE:nosp_depthplane_datagen>" --out "${CMAKE_BINARY_DIR}/fixtures/m3")
            set_tests_properties(model3_fixture PROPERTIES FIXTURES_SETUP m3_fixture TIMEOUT 300
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
            set_tests_properties(depth_plane_predictor PROPERTIES FIXTURES_REQUIRED m3_fixture)
        endif()
    endif()
endif()

# -----------------------------------------------------------------------------
# nosp_eval CLI: M2 offline hypothesis check (mean eta gate over held-out views)
# Mirrors nosp_datagen / nosp_headroom_evaluator_tests: own main() in
# src/tools/ (outside the NOSP_CORE_SOURCES glob, so nosp_app is unaffected),
# plus the tested HeadroomEvaluator library TU. Guarded by if(EXISTS) so a
# missing source file never breaks configuration.
# -----------------------------------------------------------------------------
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/HeadroomEvaluator.cpp")
    add_executable(nosp_eval
        src/tools/HeadroomEvaluator.cpp
        src/spatial/HeadroomEvaluator.cpp
        src/spatial/DatasetProvenance.cpp
        src/spatial/HeadroomAudit.cpp
    )
    target_include_directories(nosp_eval PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include
    )
    target_include_directories(nosp_eval SYSTEM PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/external
    )
    target_link_libraries(nosp_eval PRIVATE raylib)
    if(WIN32)
        target_link_libraries(nosp_eval PRIVATE winmm)
    endif()
endif()

# -----------------------------------------------------------------------------
# Baseline static partitioner test suite (plan_baseline_static_partitioner.md T1-T7)
# -----------------------------------------------------------------------------
if(NOSP_BUILD_TESTS)
    set(CMAKE_RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/tests")
    set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/tests")
    set(CMAKE_RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/tests")

    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_baseline_static_partitioner.cpp")
        add_executable(nosp_baseline_tests
            tests/spatial/test_baseline_static_partitioner.cpp
            tests/NoAllocTestHarness.cpp
            src/spatial/BruteForceIndex.cpp
            src/spatial/UniformGridIndex.cpp
            src/spatial/OctreeIndex.cpp
            src/spatial/BVHIndex.cpp
        )
        target_include_directories(nosp_baseline_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_baseline_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
            ${CMAKE_CURRENT_SOURCE_DIR}/external/Octree/include
        )
        target_include_directories(nosp_baseline_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src
        )
        target_link_libraries(nosp_baseline_tests PRIVATE raylib)
        add_test(NAME baseline_static_partitioner COMMAND nosp_baseline_tests)
    endif()

    # -----------------------------------------------------------------------------
    # PCA oriented partitioner test suite (todo `pca-oriented-partitioner`,
    # plan_pca_oriented_partitioner.md). Parity is asserted against the
    # BruteForceIndex oracle, so that TU is linked in explicitly.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_pca_oriented_index.cpp")
        add_executable(nosp_pca_oriented_tests
            tests/spatial/test_pca_oriented_index.cpp
            tests/NoAllocTestHarness.cpp
            src/render/FrustumExtractor.cpp
            src/spatial/PCAOrientedIndex.cpp
            src/spatial/BruteForceIndex.cpp
        )
        target_include_directories(nosp_pca_oriented_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_pca_oriented_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_pca_oriented_tests PRIVATE raylib)
        add_test(NAME pca_oriented_index COMMAND nosp_pca_oriented_tests)
    endif()

    # Oriented BSP builder (oriented-bsp-builder, Stage 1): sanitizer, guarantee-
    # enforcing build, fuzz, determinism, oracle parity, zero allocation.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_oriented_bsp_builder.cpp")
        add_executable(nosp_oriented_bsp_builder_tests
            tests/spatial/test_oriented_bsp_builder.cpp
            tests/NoAllocTestHarness.cpp
            src/render/FrustumExtractor.cpp
            src/spatial/OrientedBSPBuilder.cpp
            src/spatial/BruteForceIndex.cpp
            src/spatial/PCAOrientedIndex.cpp
        )
        target_include_directories(nosp_oriented_bsp_builder_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_oriented_bsp_builder_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_oriented_bsp_builder_tests PRIVATE raylib)
        add_test(NAME oriented_bsp_builder COMMAND nosp_oriented_bsp_builder_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Oriented coordinate transform test suite (todo `oriented-coordinate-transform`).
    # The wrapper is a template; the suite instantiates it over the oracle and
    # over a test-local hierarchical index.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_oriented_tree_wrapper.cpp")
        add_executable(nosp_oriented_wrapper_tests
            tests/spatial/test_oriented_tree_wrapper.cpp
            tests/NoAllocTestHarness.cpp
            src/render/FrustumExtractor.cpp
            src/spatial/OrientedTreeWrapper.cpp
            src/spatial/BruteForceIndex.cpp
        )
        target_include_directories(nosp_oriented_wrapper_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_oriented_wrapper_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_oriented_wrapper_tests PRIVATE raylib)
        add_test(NAME oriented_tree_wrapper COMMAND nosp_oriented_wrapper_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Dynamic partition controller test suite (plan_dynamic_partition_controller.md).
    # Built WITHOUT NOSP_ENABLE_ONNXRUNTIME on purpose: the suite injects stub
    # predictors, so the ONNX-backed path is compiled out and no runtime DLL is
    # required. The controller must degrade to SAH in that configuration.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_dynamic_partition_controller.cpp")
        add_executable(nosp_dynamic_partition_tests
            tests/neural/test_dynamic_partition_controller.cpp
            tests/NoAllocTestHarness.cpp
            src/neural/DynamicPartitionController.cpp
            src/neural/PredictionCache.cpp
            src/neural/InferenceCache.cpp
            src/neural/SplitStabilizer.cpp
            src/neural/PoseTensorEncoder.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/TraversalKernel.cpp
        )
        target_include_directories(nosp_dynamic_partition_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_dynamic_partition_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_dynamic_partition_tests PRIVATE raylib)
        add_test(NAME dynamic_partition_controller COMMAND nosp_dynamic_partition_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Zero-alloc runtime ratchet (runtime-latency-zero-alloc-bridge
    # `alloc-guard-first`): per-call operator-new counts of bridge inference,
    # ONNX-wired and stub refits, and grid/BVH queries, held to the measured
    # baseline. Built WITH ONNX Runtime (when present) so the real Model 2 LUT
    # export drives rows A and B.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_zero_alloc_runtime_bridge.cpp")
        add_executable(nosp_zero_alloc_runtime_bridge_tests
            tests/neural/test_zero_alloc_runtime_bridge.cpp
            tests/NoAllocTestHarness.cpp
            src/neural/DynamicPartitionController.cpp
            src/neural/PredictionCache.cpp
            src/neural/SplitStabilizer.cpp
            src/neural/OnnxRuntimeBridge.cpp
            src/neural/PoseTensorEncoder.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/TraversalKernel.cpp
            src/spatial/UniformGridIndex.cpp
            src/spatial/BVHIndex.cpp
        )
        target_include_directories(nosp_zero_alloc_runtime_bridge_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_zero_alloc_runtime_bridge_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
            ${CMAKE_CURRENT_SOURCE_DIR}/external/sparse_spatial_hash/include
            ${CMAKE_CURRENT_SOURCE_DIR}/external/bvh/src
        )
        target_link_libraries(nosp_zero_alloc_runtime_bridge_tests PRIVATE raylib)
        if(NOSP_HAVE_ONNXRUNTIME)
            target_link_libraries(nosp_zero_alloc_runtime_bridge_tests PRIVATE onnxruntime)
            target_compile_definitions(nosp_zero_alloc_runtime_bridge_tests PRIVATE
                NOSP_ENABLE_ONNXRUNTIME=1)
        endif()
        add_test(NAME zero_alloc_runtime_bridge COMMAND nosp_zero_alloc_runtime_bridge_tests)
        set_tests_properties(zero_alloc_runtime_bridge PROPERTIES
            WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
        nosp_register_onnx_test(zero_alloc_runtime_bridge nosp_zero_alloc_runtime_bridge_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Benchmark report exporter test suite (todo `automated-report-exporter`,
    # plan_automated_report_exporter.md). The exporter lives in
    # AutomatedReportExporter.{hpp,cpp}; the suite file keeps the plan's name.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark/test_report_exporter.cpp")
        add_executable(nosp_report_exporter_tests
            tests/benchmark/test_report_exporter.cpp
            src/benchmark/AutomatedReportExporter.cpp
        )
        target_include_directories(nosp_report_exporter_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_report_exporter_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_report_exporter_tests PRIVATE raylib)
        add_test(NAME report_exporter COMMAND nosp_report_exporter_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Batch data collector test suite (plan_batch_data_collector.md T1-T7)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_batch_data_collector.cpp")
        add_executable(nosp_collector_tests
            tests/spatial/test_batch_data_collector.cpp
            src/spatial/BatchDataCollector.cpp
            src/camera/OrbitTrajectory.cpp
            src/spatial/FamilyDatasetFile.cpp
            src/spatial/DatasetProvenance.cpp
            ${NOSP_MESH_ASSET_SOURCES}
            src/spatial/SplitFamily.cpp
            src/spatial/OptimalSliceEvaluator.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/TraversalKernel.cpp
            src/spatial/ViewAlignedSplitter.cpp
            src/camera/OrbitRig.cpp
            src/camera/ViewpointMetricProfiler.cpp
        )
        target_include_directories(nosp_collector_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_collector_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_collector_tests PRIVATE raylib)
        add_test(NAME batch_data_collector COMMAND nosp_collector_tests)
        # bunny-ground-truth-dataset: SHA-256 + provenance sidecar format.
        add_executable(nosp_provenance_tests
            tests/spatial/test_dataset_provenance.cpp
            src/spatial/DatasetProvenance.cpp
        )
        target_include_directories(nosp_provenance_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_provenance_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_provenance_tests PRIVATE raylib)
        add_test(NAME dataset_provenance COMMAND nosp_provenance_tests)
        # T7 (cli-smoke) executes nosp_datagen from the build dir.
        if(TARGET nosp_datagen)
            add_dependencies(nosp_collector_tests nosp_datagen)
            target_compile_definitions(nosp_collector_tests PRIVATE NOSP_DATAGEN_EXPECTED=1)
            # test-suite-load-flakiness: resolve the binary deterministically (no
            # relative-path probing) and keep the subprocess out of -j contention.
            set_tests_properties(batch_data_collector PROPERTIES
                ENVIRONMENT "NOSP_DATAGEN_EXE=$<TARGET_FILE:nosp_datagen>"
                RUN_SERIAL TRUE)
        endif()
    endif()

    # -----------------------------------------------------------------------------
    # Scenario suite test suite (benchmark-scenario-suite)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark/test_scenario.cpp")
        add_executable(nosp_scenario_tests
            tests/benchmark/test_scenario.cpp
            src/benchmark/Scenario.cpp
        )
        target_include_directories(nosp_scenario_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_scenario_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_scenario_tests PRIVATE raylib)
        add_test(NAME scenario COMMAND nosp_scenario_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Metrics telemetry collector test suite (metrics-telemetry-collector)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark/test_metrics_collector.cpp")
        add_executable(nosp_metrics_collector_tests
            tests/benchmark/test_metrics_collector.cpp
            src/benchmark/MetricsCollector.cpp
        )
        target_include_directories(nosp_metrics_collector_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_metrics_collector_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_metrics_collector_tests PRIVATE raylib)
        add_test(NAME metrics_collector COMMAND nosp_metrics_collector_tests)
    endif()

    # comparison-harness: headless RunComparison over every registered backend
    # (parity vs BruteForce, shuffled order, warm-up, failure dumps).
    # nosp_core carries src/benchmark/ComparisonHarness.cpp and its include dirs.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark/test_comparison_harness.cpp")
        add_executable(nosp_comparison_harness_tests tests/benchmark/test_comparison_harness.cpp)
        target_link_libraries(nosp_comparison_harness_tests PRIVATE nosp_core)
        add_test(NAME comparison_harness COMMAND nosp_comparison_harness_tests)
    endif()

    # -----------------------------------------------------------------------------
    # RenderDoc hook test suite (renderdoc-capture-validation)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark/test_renderdoc_hook.cpp")
        add_executable(nosp_renderdoc_tests
            tests/benchmark/test_renderdoc_hook.cpp
            src/benchmark/RenderDocHook.cpp
        )
        target_include_directories(nosp_renderdoc_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_renderdoc_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_renderdoc_tests PRIVATE raylib)
        add_test(NAME renderdoc_hook COMMAND nosp_renderdoc_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Performance acceptance gate test suite (performance-acceptance-gate)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/benchmark/test_acceptance_gate.cpp")
        add_executable(nosp_acceptance_gate_tests
            tests/benchmark/test_acceptance_gate.cpp
            src/benchmark/AcceptanceGate.cpp
        )
        target_include_directories(nosp_acceptance_gate_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_acceptance_gate_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_acceptance_gate_tests PRIVATE raylib)
        add_test(NAME acceptance_gate COMMAND nosp_acceptance_gate_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Split temporal stabilizer test suite (split-temporal-stabilizer)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_split_stabilizer.cpp")
        add_executable(nosp_split_stabilizer_tests
            tests/neural/test_split_stabilizer.cpp
            src/neural/SplitStabilizer.cpp
        )
        target_include_directories(nosp_split_stabilizer_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_split_stabilizer_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_split_stabilizer_tests PRIVATE raylib)
        add_test(NAME split_stabilizer COMMAND nosp_split_stabilizer_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Prediction cache test suite (prediction-cache)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_prediction_cache.cpp")
        add_executable(nosp_prediction_cache_tests
            tests/neural/test_prediction_cache.cpp
            tests/NoAllocTestHarness.cpp
            src/neural/PredictionCache.cpp
        )
        target_include_directories(nosp_prediction_cache_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_prediction_cache_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_prediction_cache_tests PRIVATE raylib)
        add_test(NAME prediction_cache COMMAND nosp_prediction_cache_tests)
    endif()

    # Inference cache seam (inference-cache-interface): NoOp / Populated / PredictionCache
    # adapter behind one InferenceCache interface; zero-allocation Lookup.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_inference_cache.cpp")
        add_executable(nosp_inference_cache_tests
            tests/neural/test_inference_cache.cpp
            tests/NoAllocTestHarness.cpp
            src/neural/InferenceCache.cpp
            src/neural/PredictionCache.cpp
        )
        target_include_directories(nosp_inference_cache_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_inference_cache_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_inference_cache_tests PRIVATE raylib)
        add_test(NAME inference_cache COMMAND nosp_inference_cache_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Model hot reload test suite (model-hot-reload)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_model_hot_reload.cpp")
        add_executable(nosp_model_hot_reload_tests
            tests/neural/test_model_hot_reload.cpp
            src/neural/ModelHotReload.cpp
            src/neural/OnnxRuntimeBridge.cpp
        )
        target_include_directories(nosp_model_hot_reload_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_model_hot_reload_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_model_hot_reload_tests PRIVATE raylib)
        if(NOSP_HAVE_ONNXRUNTIME)
            target_link_libraries(nosp_model_hot_reload_tests PRIVATE onnxruntime)
            target_compile_definitions(nosp_model_hot_reload_tests PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
        endif()
        add_test(NAME model_hot_reload COMMAND nosp_model_hot_reload_tests)
        # The frame-time Done-when (no frame > 2x median) is a wall-clock bound:
        # asserted only in the serial perf registration.
        nosp_add_perf_test(model_hot_reload nosp_model_hot_reload_tests)
        set_tests_properties(model_hot_reload_perf PROPERTIES SKIP_RETURN_CODE 77)
        nosp_register_onnx_test(model_hot_reload nosp_model_hot_reload_tests)
    endif()
    # batch-inference-precompute: batched Model 2 inference over an OrbitRig
    # Shells grid == the single-pose path; shared Refit sanitisation.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_batch_precompute.cpp")
        add_executable(nosp_batch_precompute_tests
            tests/neural/test_batch_precompute.cpp
            src/neural/BatchPrecompute.cpp
            src/neural/OnnxRuntimeBridge.cpp
            src/neural/PoseTensorEncoder.cpp
            src/camera/OrbitRig.cpp
        )
        target_include_directories(nosp_batch_precompute_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_batch_precompute_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_batch_precompute_tests PRIVATE raylib)
        if(NOSP_HAVE_ONNXRUNTIME)
            target_link_libraries(nosp_batch_precompute_tests PRIVATE onnxruntime)
            target_compile_definitions(nosp_batch_precompute_tests PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
        endif()
        add_test(NAME batch_precompute COMMAND nosp_batch_precompute_tests)
        nosp_register_onnx_test(batch_precompute nosp_batch_precompute_tests)
        # onnxruntime-runtime-bridge: Python-ORT reference parity (1e-6), zero-alloc
        # steady-state Infer, opt-in mock backend.
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_ort_bridge_reference.cpp")
            add_executable(nosp_ort_bridge_reference_tests
                tests/neural/test_ort_bridge_reference.cpp
                tests/NoAllocTestHarness.cpp
                src/neural/OnnxRuntimeBridge.cpp
            )
            target_include_directories(nosp_ort_bridge_reference_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
            target_include_directories(nosp_ort_bridge_reference_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
            target_link_libraries(nosp_ort_bridge_reference_tests PRIVATE raylib)
            if(NOSP_HAVE_ONNXRUNTIME)
                target_link_libraries(nosp_ort_bridge_reference_tests PRIVATE onnxruntime)
                target_compile_definitions(nosp_ort_bridge_reference_tests PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
            endif()
            add_test(NAME ort_bridge_reference COMMAND nosp_ort_bridge_reference_tests)
        endif()
        # cache-heatmap-store / offline-bake-tool / cache-vs-live-parity-gate:
        # nosp_cache_bake writes a fingerprinted, CRC-checked inference-cache store;
        # the parity test checks store round trip, stale refusal and cache == live.
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/InferenceCacheBakeMain.cpp")
            add_executable(nosp_cache_bake
                src/tools/InferenceCacheBakeMain.cpp
                src/neural/InferenceCacheStore.cpp
                src/neural/InferenceCache.cpp
                src/neural/PredictionCache.cpp
                src/neural/BatchPrecompute.cpp
                src/neural/OnnxRuntimeBridge.cpp
                src/neural/PoseTensorEncoder.cpp
                src/camera/OrbitRig.cpp
                src/spatial/DatasetProvenance.cpp
            )
            target_include_directories(nosp_cache_bake PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
            target_include_directories(nosp_cache_bake SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
            target_link_libraries(nosp_cache_bake PRIVATE raylib)
            if(NOSP_HAVE_ONNXRUNTIME)
                target_link_libraries(nosp_cache_bake PRIVATE onnxruntime)
                target_compile_definitions(nosp_cache_bake PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
            endif()
        endif()
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_inference_cache_parity.cpp")
            add_executable(nosp_inference_cache_parity_tests
                tests/neural/test_inference_cache_parity.cpp
                tests/NoAllocTestHarness.cpp
                src/neural/InferenceCacheStore.cpp
                src/neural/InferenceCache.cpp
                src/neural/PredictionCache.cpp
                src/neural/BatchPrecompute.cpp
                src/neural/OnnxRuntimeBridge.cpp
                src/neural/PoseTensorEncoder.cpp
                src/camera/OrbitRig.cpp
                src/spatial/DatasetProvenance.cpp
            )
            target_include_directories(nosp_inference_cache_parity_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
            target_include_directories(nosp_inference_cache_parity_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
            target_link_libraries(nosp_inference_cache_parity_tests PRIVATE raylib)
            add_test(NAME inference_cache_parity COMMAND nosp_inference_cache_parity_tests)
            # Both parity tests use the same temp folder (TempDir() in the test).
            set_tests_properties(inference_cache_parity PROPERTIES RESOURCE_LOCK inference_cache_tempdir)
            set_tests_properties(inference_cache_parity PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
            if(NOSP_HAVE_ONNXRUNTIME)
                target_link_libraries(nosp_inference_cache_parity_tests PRIVATE onnxruntime)
                target_compile_definitions(nosp_inference_cache_parity_tests PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
                nosp_register_onnx_test(inference_cache_parity nosp_inference_cache_parity_tests)
                if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
                    add_test(NAME inference_cache_parity_dynamic
                        COMMAND nosp_inference_cache_parity_tests
                                "${CMAKE_BINARY_DIR}/fixtures/m2_dynamic/nosp_model2_dummy_dynamic.onnx")
                    set_tests_properties(inference_cache_parity_dynamic PROPERTIES RESOURCE_LOCK inference_cache_tempdir)
                    set_tests_properties(inference_cache_parity_dynamic PROPERTIES FIXTURES_REQUIRED m2_dynamic)
                    nosp_register_onnx_test(inference_cache_parity_dynamic nosp_inference_cache_parity_tests)
                endif()
            endif()
            set_tests_properties(ort_bridge_reference PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}")
            nosp_register_onnx_test(ort_bridge_reference nosp_ort_bridge_reference_tests)
        endif()
        # The shipped nosp_model2_lut.onnx has a static batch of 1, so the
        # whole-grid and chunk 7 / 64 checks need a dynamic-batch graph: export
        # the seeded reference Model 2 (`--dummy`, no training) into the build
        # tree and run the same suite on it.
        if(NOSP_HAVE_ONNXRUNTIME AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
            add_test(NAME model2_dynamic_fixture
                COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                        "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/export_model2_onnx.py" --dummy unused
                        "${CMAKE_BINARY_DIR}/fixtures/m2_dynamic/nosp_model2_dummy_dynamic.onnx")
            set_tests_properties(model2_dynamic_fixture PROPERTIES FIXTURES_SETUP m2_dynamic TIMEOUT 300
                WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
            add_test(NAME batch_precompute_dynamic
                COMMAND nosp_batch_precompute_tests "${CMAKE_BINARY_DIR}/fixtures/m2_dynamic/nosp_model2_dummy_dynamic.onnx")
            set_tests_properties(batch_precompute_dynamic PROPERTIES FIXTURES_REQUIRED m2_dynamic)
            nosp_register_onnx_test(batch_precompute_dynamic nosp_batch_precompute_tests)
        endif()
    endif()
    # online-retraining-trigger (plan Stage 3 Item 1): non-blocking child launcher;
    # the test re-runs its own executable as the child (no external tools).
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_process_launcher.cpp")
        add_executable(nosp_process_launcher_tests
            tests/neural/test_process_launcher.cpp
            src/neural/ProcessLauncher.cpp
        )
        target_include_directories(nosp_process_launcher_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        add_test(NAME process_launcher COMMAND nosp_process_launcher_tests)
        nosp_add_perf_test(process_launcher nosp_process_launcher_tests)
    endif()
    # online-retraining-trigger (plan Stage 3 Item 2): drift statistic + hysteresis.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_drift_monitor.cpp")
        add_executable(nosp_drift_monitor_tests tests/neural/test_drift_monitor.cpp)
        target_include_directories(nosp_drift_monitor_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        add_test(NAME drift_monitor COMMAND nosp_drift_monitor_tests)
    endif()
    # online-retraining-trigger (plan Stage 2 Item 2): buffered live poses ->
    # nosp_datagen --poses shard -> nosp_dataset_verify, all via ProcessLauncher.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_retrain_shard.cpp"
       AND TARGET nosp_datagen AND TARGET nosp_dataset_verify)
        add_executable(nosp_retrain_shard_tests
            tests/neural/test_retrain_shard.cpp
            src/neural/RetrainShard.cpp
            src/neural/ProcessLauncher.cpp
            src/spatial/DatasetProvenance.cpp
            src/camera/OrbitRig.cpp
        )
        target_include_directories(nosp_retrain_shard_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_retrain_shard_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_retrain_shard_tests PRIVATE raylib)
        add_dependencies(nosp_retrain_shard_tests nosp_datagen nosp_dataset_verify)
        add_test(NAME retrain_shard
            COMMAND nosp_retrain_shard_tests $<TARGET_FILE:nosp_datagen> $<TARGET_FILE:nosp_dataset_verify>)
    endif()
    # knn-active-labelling `knn-active-label-tool`: the tool on a real multi-shell
    # bunny pool -- relabel bit-equality, thread invariance, tampered pool, bad ids.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_knn_active_selection.cpp"
       AND TARGET nosp_datagen AND TARGET nosp_knn_active_label)
        add_executable(nosp_knn_active_selection_tests
            tests/neural/test_knn_active_selection.cpp
            src/neural/ProcessLauncher.cpp
            src/spatial/DatasetProvenance.cpp
            src/camera/OrbitRig.cpp
        )
        target_include_directories(nosp_knn_active_selection_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_knn_active_selection_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_knn_active_selection_tests PRIVATE raylib)
        add_dependencies(nosp_knn_active_selection_tests nosp_datagen nosp_knn_active_label)
        add_test(NAME knn_active_selection
            COMMAND nosp_knn_active_selection_tests $<TARGET_FILE:nosp_datagen>
                    $<TARGET_FILE:nosp_knn_active_label> "${CMAKE_SOURCE_DIR}")
        set_tests_properties(knn_active_selection PROPERTIES TIMEOUT 300)
    endif()
    # knn-active-labelling (playground idea 30): acquisition arms, reveal honesty
    # (no unlabelled cost read), budgets, determinism and the condensing invariant.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/playground/test_knn_active_labelling.py"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
        add_test(NAME knn_active_labelling_py
            COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                    -m unittest -v test_knn_active_labelling)
        set_tests_properties(knn_active_labelling_py PROPERTIES
            WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/tests/playground" TIMEOUT 120)
    endif()
    # onion-knn-prototype-solver (playground idea 32): conformal hit-threshold calibration.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/playground/test_onion_knn_prototype_solver.py"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe")
        add_test(NAME onion_knn_prototype_solver_py
            COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                    -m unittest -v test_onion_knn_prototype_solver)
        set_tests_properties(onion_knn_prototype_solver_py PROPERTIES
            WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/tests/playground" TIMEOUT 120)
    endif()
    # online-retraining-trigger (plan Stage 2 Items 1-3): coordinator state machine
    # with fake datagen / trainer children (the test exe itself).
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_retrain_coordinator.cpp")
        add_executable(nosp_retrain_coordinator_tests
            tests/neural/test_retrain_coordinator.cpp
            src/neural/RetrainCoordinator.cpp
            src/neural/RetrainShard.cpp
            src/neural/ProcessLauncher.cpp
            src/spatial/DatasetProvenance.cpp
        )
        target_include_directories(nosp_retrain_coordinator_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_retrain_coordinator_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_retrain_coordinator_tests PRIVATE raylib)
        add_test(NAME retrain_coordinator COMMAND nosp_retrain_coordinator_tests)
    endif()


    # -----------------------------------------------------------------------------
    # Recursive node-wise predictor test suite (recursive-node-wise-predictor):
    # cost-kernel parity against the shipped profiler, the frozen feature order,
    # the predictor/ONNX contract and the D = 4 latency budget. Links
    # tests/NoAllocTestHarness.cpp -- exactly one definition TU per executable,
    # per that header's ownership contract.
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_recursive_predictor.cpp")
        add_executable(nosp_recursive_predictor_tests
            tests/neural/test_recursive_predictor.cpp
            tests/NoAllocTestHarness.cpp
            src/neural/RecursivePredictor.cpp
            src/spatial/HierarchicalLabeler.cpp
            src/spatial/HierarchicalDatasetExporter.cpp
            src/spatial/SplitFamily.cpp
            src/spatial/OptimalSliceEvaluator.cpp
            src/spatial/MeshSplitter.cpp
            src/spatial/SplitConstrainedBuilder.cpp
            src/spatial/ViewAlignedSplitter.cpp
            src/spatial/TraversalKernel.cpp
            src/camera/ViewpointMetricProfiler.cpp
        )
        target_include_directories(nosp_recursive_predictor_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_recursive_predictor_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_recursive_predictor_tests PRIVATE raylib)
        if(NOSP_HAVE_ONNXRUNTIME)
            target_link_libraries(nosp_recursive_predictor_tests PRIVATE onnxruntime)
            target_compile_definitions(nosp_recursive_predictor_tests PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
        endif()
        add_test(NAME recursive_predictor COMMAND nosp_recursive_predictor_tests)
        nosp_register_onnx_test(recursive_predictor nosp_recursive_predictor_tests)
    endif()


    # -----------------------------------------------------------------------------
    # Viewpoint radar test suite (viewpoint-coverage-radar)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/test_viewpoint_radar.cpp")
        add_executable(nosp_viewpoint_radar_tests
            tests/render/test_viewpoint_radar.cpp
            src/render/ViewpointRadar.cpp
        )
        target_include_directories(nosp_viewpoint_radar_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_viewpoint_radar_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_viewpoint_radar_tests PRIVATE raylib)
        add_test(NAME viewpoint_radar COMMAND nosp_viewpoint_radar_tests)

        # GizmoOverlays.hpp: header-only, deliberately not a nosp_core source.
        add_executable(nosp_gizmo_overlays_tests
            tests/render/test_gizmo_overlays.cpp
            src/render/FrustumExtractor.cpp
            src/render/ViewpointRadar.cpp
        )
        target_include_directories(nosp_gizmo_overlays_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_gizmo_overlays_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_gizmo_overlays_tests PRIVATE raylib)
        add_test(NAME gizmo_overlays COMMAND nosp_gizmo_overlays_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Instanced renderer test suite (raylib-instanced-renderer)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/test_instanced_renderer.cpp")
        add_executable(nosp_instanced_renderer_tests
            tests/render/test_instanced_renderer.cpp
            src/render/InstancedRenderer.cpp
            # raylib-instanced-renderer: submitted count vs a real backend query.
            src/spatial/BruteForceIndex.cpp
        )
        target_include_directories(nosp_instanced_renderer_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_instanced_renderer_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_instanced_renderer_tests PRIVATE raylib)
        add_test(NAME instanced_renderer COMMAND nosp_instanced_renderer_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Interactive viewer presets test suite (interactive-viewer-templates)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/test_viewer_presets.cpp")
        add_executable(nosp_viewer_presets_tests
            tests/render/test_viewer_presets.cpp
            src/render/ViewerPresets.cpp
            src/render/ViewpointRadar.cpp
            src/render/TelemetryOverlayHUD.cpp
            src/render/PartitionGizmoVisualizer.cpp
        )
        target_include_directories(nosp_viewer_presets_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_viewer_presets_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_viewer_presets_tests PRIVATE raylib)
        add_test(NAME viewer_presets COMMAND nosp_viewer_presets_tests)
    endif()

    # Shared headless frustum extractor (shared-frustum-extractor): the
    # ComputeViewProjection + Gribb-Hartmann matrix path vs a clip-space oracle
    # and vs MakeFrustumFromCamera.
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/test_frustum_extractor.cpp")
        add_executable(nosp_frustum_extractor_tests
            tests/render/test_frustum_extractor.cpp
            src/render/FrustumExtractor.cpp
        )
        target_include_directories(nosp_frustum_extractor_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_frustum_extractor_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_frustum_extractor_tests PRIVATE raylib)
        add_test(NAME frustum_extractor COMMAND nosp_frustum_extractor_tests)
    endif()

    # -----------------------------------------------------------------------------
    # NOSP neural index test suite (nosp-neural-index)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_nosp_neural_index.cpp")
        add_executable(nosp_neural_index_tests
            tests/spatial/test_nosp_neural_index.cpp
            tests/NoAllocTestHarness.cpp
            src/render/FrustumExtractor.cpp
            src/spatial/NOSPNeuralIndex.cpp
            src/spatial/BruteForceIndex.cpp
            src/spatial/ViewAlignedSplitter.cpp
            src/spatial/MeshSplitter.cpp
        )
        target_include_directories(nosp_neural_index_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_neural_index_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_neural_index_tests PRIVATE raylib)
        add_test(NAME nosp_neural_index COMMAND nosp_neural_index_tests)
    endif()
    # neural-index-real-predictor: the extracted dominant-axis baseline matches the
    # legacy rule bit for bit (DominantAxisIndex.cpp / PoseTensorEncoder.cpp are
    # added by the end-of-file NOSPNeuralIndex sweep).
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_dominant_axis_index.cpp")
        add_executable(nosp_dominant_axis_index_tests
            tests/spatial/test_dominant_axis_index.cpp
            src/render/FrustumExtractor.cpp
            src/spatial/NOSPNeuralIndex.cpp
            src/spatial/BruteForceIndex.cpp
            src/spatial/ViewAlignedSplitter.cpp
            src/spatial/MeshSplitter.cpp
        )
        target_include_directories(nosp_dominant_axis_index_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_dominant_axis_index_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_dominant_axis_index_tests PRIVATE raylib)
        add_test(NAME dominant_axis_index COMMAND nosp_dominant_axis_index_tests)
    endif()
    # neural-index-real-predictor: instance-culling labels (.nospinst) and the
    # nearest-labelled-pose oracle predictor.
    foreach(_nosp_inst_test IN ITEMS instance_labeler oracle_split_predictor)
        if(_nosp_inst_test STREQUAL "instance_labeler")
            set(_nosp_inst_src tests/spatial/test_instance_labeler.cpp)
        else()
            set(_nosp_inst_src tests/spatial/test_oracle_split_predictor.cpp src/spatial/OracleSplitPredictor.cpp)
        endif()
        list(GET _nosp_inst_src 0 _nosp_inst_main)
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${_nosp_inst_main}")
            add_executable(nosp_${_nosp_inst_test}_tests
                ${_nosp_inst_src}
                src/spatial/InstanceCullingLabeler.cpp
                src/render/FrustumExtractor.cpp
                src/spatial/NOSPNeuralIndex.cpp
                src/spatial/BruteForceIndex.cpp
                src/spatial/ViewAlignedSplitter.cpp
                src/spatial/MeshSplitter.cpp
            )
            target_include_directories(nosp_${_nosp_inst_test}_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
            target_include_directories(nosp_${_nosp_inst_test}_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
            target_link_libraries(nosp_${_nosp_inst_test}_tests PRIVATE raylib)
            add_test(NAME ${_nosp_inst_test} COMMAND nosp_${_nosp_inst_test}_tests)
        endif()
    endforeach()

    # -----------------------------------------------------------------------------
    # TinyBVH index test suite (tinybvh-backend)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_tinybvh_index.cpp")
        add_executable(nosp_tinybvh_index_tests
            tests/spatial/test_tinybvh_index.cpp
            src/spatial/TinyBVHIndex.cpp
            src/spatial/TinyBVHImpl.cpp
            src/spatial/BruteForceIndex.cpp
        )
        target_include_directories(nosp_tinybvh_index_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_tinybvh_index_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_tinybvh_index_tests PRIVATE raylib)
        add_test(NAME tinybvh_index COMMAND nosp_tinybvh_index_tests)
    endif()

    # -----------------------------------------------------------------------------
    # Headroom evaluator test suite (offline-headroom-evaluator)
    # -----------------------------------------------------------------------------
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_headroom_evaluator.cpp")
        add_executable(nosp_headroom_evaluator_tests
            tests/spatial/test_headroom_evaluator.cpp
            src/spatial/HeadroomEvaluator.cpp
        )
        target_include_directories(nosp_headroom_evaluator_tests PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/include
        )
        target_include_directories(nosp_headroom_evaluator_tests SYSTEM PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/external
        )
        target_link_libraries(nosp_headroom_evaluator_tests PRIVATE raylib)
        add_test(NAME headroom_evaluator COMMAND nosp_headroom_evaluator_tests)
    endif()
endif()

# ---- svm-curved-occlusion-split: U1 ----
# U0 shared prerequisites + idea U1 (plan_svm_curved_occlusion_split.md; the
# idea-19 Phase I modules are built here per that plan's §7 "Dependency risk").
# nosp_svm_surface: thin dispatcher + one file per mode. Every
# src/tools/svm_surface/Mode*.cpp is globbed in, so U2/U3/U4 modes register by
# existing; a mode's extra library sources go in its owner's block BELOW this
# one via target_sources(nosp_svm_surface PRIVATE ...). The U2-U4 library files
# named in the plan are also picked up here when they exist.
set(_nosp_svm_u1_core_sources
    src/spatial/VisibilityIdBuffer.cpp
    src/spatial/NearFarSplitScore.cpp
    src/spatial/MeshWindingCheck.cpp
    src/spatial/OcclusionSplitOracle.cpp
    src/spatial/TriangleClusterSet.cpp
    src/spatial/VisibilityLabelFile.cpp
    src/spatial/ConditionalSurfaceField.cpp
    src/spatial/BinnedSAHSplitter.cpp
    src/spatial/ViewpointMetricProfiler.cpp
    src/spatial/MeshSplitter.cpp
    src/camera/OrbitRig.cpp
    src/render/FrustumExtractor.cpp
    ${NOSP_MESH_ASSET_SOURCES}
)
file(GLOB _nosp_svm_mode_sources CONFIGURE_DEPENDS
    "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/svm_surface/Mode*.cpp")
# Isolated U1 trees (build-variants/svm-u1) can build without peer modes that
# are still landing; the default (OFF) builds every mode.
option(NOSP_SVM_SURFACE_U1_MODES_ONLY "nosp_svm_surface: only the U1 modes (labels, audit, eval)" OFF)
if(NOSP_SVM_SURFACE_U1_MODES_ONLY)
    list(FILTER _nosp_svm_mode_sources INCLUDE REGEX "/Mode(Labels|Audit|Eval)\\.cpp$")
endif()
add_executable(nosp_svm_surface
    src/tools/SvmSurfaceMain.cpp
    src/tools/svm_surface/Common.cpp
    # AcLineStatus() for the query / occluders / envelope modes (timing refuses battery).
    src/tools/PowerStatusWin.cpp
    ${_nosp_svm_mode_sources}
    ${_nosp_svm_u1_core_sources}
    src/spatial/DatasetProvenance.cpp
    src/neural/SurfaceCoefficientPredictor.cpp
    src/neural/OnnxRuntimeBridge.cpp
)
foreach(_nosp_svm_peer IN ITEMS
        src/spatial/SurfacePrunedQuery.cpp
        src/spatial/CpuHiZ.cpp
        src/spatial/OccluderSelection.cpp
        src/spatial/DirectionalVisibilityEnvelope.cpp)
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${_nosp_svm_peer}")
        target_sources(nosp_svm_surface PRIVATE ${_nosp_svm_peer})
    endif()
endforeach()
target_include_directories(nosp_svm_surface PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(nosp_svm_surface SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
target_link_libraries(nosp_svm_surface PRIVATE raylib)
# The test block above leaves CMAKE_RUNTIME_OUTPUT_DIRECTORY at build/tests;
# a tool belongs in build/bin next to nosp_datagen.
set_target_properties(nosp_svm_surface PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
if(NOSP_HAVE_ONNXRUNTIME)
    target_link_libraries(nosp_svm_surface PRIVATE onnxruntime)
    target_compile_definitions(nosp_svm_surface PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
endif()

if(NOSP_BUILD_TESTS)
    # One executable per suite (each test file owns its main()).
    foreach(_nosp_svm_suite IN ITEMS
            visibility_id_buffer mesh_winding_check near_far_split_score exact_key_cut
            triangle_cluster_set vis_label_file conditional_surface_field)
        set(_nosp_svm_test_src "tests/spatial/test_${_nosp_svm_suite}.cpp")
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${_nosp_svm_test_src}")
            add_executable(nosp_${_nosp_svm_suite}_tests
                ${_nosp_svm_test_src}
                tests/NoAllocTestHarness.cpp
                ${_nosp_svm_u1_core_sources}
            )
            target_include_directories(nosp_${_nosp_svm_suite}_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
            target_include_directories(nosp_${_nosp_svm_suite}_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
            target_link_libraries(nosp_${_nosp_svm_suite}_tests PRIVATE raylib)
            add_test(NAME ${_nosp_svm_suite} COMMAND nosp_${_nosp_svm_suite}_tests)
            set_tests_properties(${_nosp_svm_suite} PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
        endif()
    endforeach()

    # surface_coefficient_predictor: the CTest script exports a small field to
    # ONNX with the training venv, then runs the C++ parity / batching / no-alloc
    # checks against it (skip code 77 without ONNX Runtime or the venv).
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_surface_coefficient_predictor.cpp")
        add_executable(nosp_surface_coefficient_predictor_tests
            tests/neural/test_surface_coefficient_predictor.cpp
            tests/NoAllocTestHarness.cpp
            ${_nosp_svm_u1_core_sources}
            src/neural/SurfaceCoefficientPredictor.cpp
            src/neural/OnnxRuntimeBridge.cpp
        )
        target_include_directories(nosp_surface_coefficient_predictor_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_surface_coefficient_predictor_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_surface_coefficient_predictor_tests PRIVATE raylib)
        if(NOSP_HAVE_ONNXRUNTIME)
            target_link_libraries(nosp_surface_coefficient_predictor_tests PRIVATE onnxruntime)
            target_compile_definitions(nosp_surface_coefficient_predictor_tests PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
        endif()
        add_test(NAME surface_coefficient_predictor
            COMMAND "${CMAKE_COMMAND}"
                    "-DPY=${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
                    "-DEXE=$<TARGET_FILE:nosp_surface_coefficient_predictor_tests>"
                    "-DREPO=${CMAKE_CURRENT_SOURCE_DIR}"
                    "-DOUT=${CMAKE_BINARY_DIR}/svm_surface_fixture"
                    -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/surface_coefficient_predictor.cmake")
        set_tests_properties(surface_coefficient_predictor PROPERTIES
            WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}" TIMEOUT 300 SKIP_REGULAR_EXPRESSION "SKIP_77")
        nosp_register_onnx_test(surface_coefficient_predictor nosp_surface_coefficient_predictor_tests)
    endif()
endif()

# occlusion-aware-near-far-split (idea 19): nosp_occ_split audit (G1 gate) and
# curve (64 stations per view) on the Phase I modules above; its own target so
# the idea-27 binary (nosp_svm_surface) is not relinked by it.
add_executable(nosp_occ_split
    src/tools/OcclusionSplitMain.cpp
    ${_nosp_svm_u1_core_sources}
)
target_include_directories(nosp_occ_split PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(nosp_occ_split SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
target_link_libraries(nosp_occ_split PRIVATE raylib)
set_target_properties(nosp_occ_split PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
if(NOSP_BUILD_TESTS)
    add_test(NAME occ_split_cli
        COMMAND ${CMAKE_COMMAND} "-DOCC=$<TARGET_FILE:nosp_occ_split>"
            "-DOUT=${CMAKE_BINARY_DIR}/occ_split_cli"
            -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/occ_split_cli.cmake")
    set_tests_properties(occ_split_cli PROPERTIES TIMEOUT 120 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()
# occ-cluster-buckets: 64-tri clusters presorted per 162 direction bins (near set =
# a prefix range) + nosp_occ_buckets fidelity vs the exact per-triangle cut.
add_executable(nosp_occ_buckets
    src/tools/OccClusterBucketsMain.cpp
    src/spatial/OccClusterBuckets.cpp
    ${_nosp_svm_u1_core_sources}
)
target_include_directories(nosp_occ_buckets PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_include_directories(nosp_occ_buckets SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
target_link_libraries(nosp_occ_buckets PRIVATE raylib)
set_target_properties(nosp_occ_buckets PROPERTIES
    RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
    RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
if(NOSP_BUILD_TESTS)
    add_executable(nosp_occ_cluster_buckets_tests
        tests/spatial/test_occ_cluster_buckets.cpp tests/NoAllocTestHarness.cpp)
    target_link_libraries(nosp_occ_cluster_buckets_tests PRIVATE nosp_core)
    add_test(NAME occ_cluster_buckets COMMAND nosp_occ_cluster_buckets_tests)
    set_tests_properties(occ_cluster_buckets PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()
# ---- end U1 ----

# ---- svm-curved-occlusion-split: U3 ----
# Idea U3 (lossless SVM-ranked two-pass occlusion culling,
# plan_svm_curved_occlusion_split.md Stage 1 Items 7-8, Stage 3 Items 11-12).
if(NOSP_BUILD_TESTS)
    # cpu_hiz: conservative Hi-Z never rejects a box owning a visible pixel
    # (bunny, dragon_res4, stacked plates x 64 poses; test-local exact raster).
    add_executable(nosp_cpu_hiz_tests
        tests/spatial/test_cpu_hiz.cpp
        tests/NoAllocTestHarness.cpp
        src/spatial/CpuHiZ.cpp
        src/spatial/ViewpointMetricProfiler.cpp
        src/spatial/MeshSplitter.cpp
        src/camera/OrbitRig.cpp
        src/render/FrustumExtractor.cpp
        ${NOSP_MESH_ASSET_SOURCES}
    )
    target_include_directories(nosp_cpu_hiz_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_cpu_hiz_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_cpu_hiz_tests PRIVATE raylib)
    add_test(NAME cpu_hiz COMMAND nosp_cpu_hiz_tests)
    set_tests_properties(cpu_hiz PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")

    # occluder_selection: every occluder source is lossless (P = 0, exact
    # ID-buffer diff) on every frame; oracle E = 1 on a hand-built scene.
    add_executable(nosp_occluder_selection_tests
        tests/spatial/test_occluder_selection.cpp
        tests/NoAllocTestHarness.cpp
        src/spatial/OccluderSelection.cpp
        src/spatial/CpuHiZ.cpp
        src/spatial/VisibilityIdBuffer.cpp
        src/spatial/TriangleClusterSet.cpp
        src/spatial/BinnedSAHSplitter.cpp
        src/spatial/ViewpointMetricProfiler.cpp
        src/spatial/MeshSplitter.cpp
        src/camera/OrbitRig.cpp
        src/render/FrustumExtractor.cpp
        ${NOSP_MESH_ASSET_SOURCES}
    )
    target_include_directories(nosp_occluder_selection_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_occluder_selection_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_occluder_selection_tests PRIVATE raylib)
    add_test(NAME occluder_selection COMMAND nosp_occluder_selection_tests)
    set_tests_properties(occluder_selection PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()
# `occluders` / `bench_twopass` modes (src/tools/svm_surface/ModeOccluders.cpp):
# the bench body has no main() (core glob), so it is linked into the tool here.
# CpuHiZ.cpp and OccluderSelection.cpp are attached by the U1 block.
if(TARGET nosp_svm_surface)
    target_sources(nosp_svm_surface PRIVATE src/benchmark/TwoPassOcclusionBench.cpp)
endif()
# ---- end U3 ----

# ---- svm-curved-occlusion-split: U4 ----
# Idea U4 (baked per-node SH directional visibility envelopes,
# plan_svm_curved_occlusion_split.md Stage 1 Item 9, Stage 3 Items 13-14).
# src/spatial/DirectionalVisibilityEnvelope.cpp itself is picked up by the core glob.
if(NOSP_BUILD_TESTS)
    add_executable(nosp_directional_visibility_envelope_tests
        tests/spatial/test_directional_visibility_envelope.cpp
        tests/NoAllocTestHarness.cpp
        src/spatial/DirectionalVisibilityEnvelope.cpp
    )
    target_include_directories(nosp_directional_visibility_envelope_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_directional_visibility_envelope_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_directional_visibility_envelope_tests PRIVATE raylib)
    add_test(NAME directional_visibility_envelope COMMAND nosp_directional_visibility_envelope_tests)
endif()
# ---- end U4 ----

# ---- svm-curved-occlusion-split: U2 ----
# Idea U2 (surface-pruned cluster-BVH query, plan_svm_curved_occlusion_split.md
# Stage 1 Item 6, Stage 2 Items 7-8, Stage 3 Items 9-10).
# src/spatial/SurfacePrunedQuery.cpp and src/benchmark/SurfaceCullRenderBench.cpp
# are picked up by the core glob (the bench defines no main(); it runs as the
# `bench` mode of nosp_svm_surface, next to the `query` mode in
# src/tools/svm_surface/ModeQuery.cpp).
if(NOSP_BUILD_TESTS)
    add_executable(nosp_surface_pruned_query_tests
        tests/spatial/test_surface_pruned_query.cpp
        tests/NoAllocTestHarness.cpp
        src/spatial/SurfacePrunedQuery.cpp
        src/spatial/ConditionalSurfaceField.cpp
        src/spatial/TriangleClusterSet.cpp
        src/spatial/BinnedSAHSplitter.cpp
        src/spatial/BruteForceIndex.cpp
        src/camera/OrbitRig.cpp
        src/render/FrustumExtractor.cpp
        ${NOSP_MESH_ASSET_SOURCES}
    )
    target_include_directories(nosp_surface_pruned_query_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_surface_pruned_query_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_surface_pruned_query_tests PRIVATE raylib)
    add_test(NAME surface_pruned_query COMMAND nosp_surface_pruned_query_tests)
    set_tests_properties(surface_pruned_query PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()
# The query / bench modes need these library sources inside nosp_svm_surface,
# whose U1 block may sit anywhere in this file: attach them at the end of the
# directory (deferred), when the target is guaranteed to exist if it exists at all.
function(_nosp_svm_surface_attach_u2)
    if(TARGET nosp_svm_surface)
        target_sources(nosp_svm_surface PRIVATE
            ${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/SurfacePrunedQuery.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/src/benchmark/SurfaceCullRenderBench.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/src/camera/OrbitRig.cpp
            ${CMAKE_CURRENT_SOURCE_DIR}/src/render/FrustumExtractor.cpp
        )
    endif()
endfunction()
cmake_language(DEFER CALL _nosp_svm_surface_attach_u2)
# ---- end U2 ----

# Idea 26 (path segment swap scheduler, plan_path_segment_swap_scheduler.md
# Stage 1 Items 1, 4, 5, 6): segmentation, FlatBVH serializer, DP oracle and
# perturber, each with a small link set (the serializer test uses SAH trees;
# the section M path-weighted trees are exercised by the wave-2 suites below).
if(NOSP_BUILD_TESTS)
    set(_nosp_swap_suites
        "path_segmentation|src/spatial/PathSegmentation.cpp,src/spatial/DatasetProvenance.cpp"
        "flatbvh_serialize|src/spatial/FlatBvhSerialize.cpp,src/spatial/SplitConstrainedBuilder.cpp,src/spatial/MeshSplitter.cpp,src/spatial/TraversalKernel.cpp"
        "swap_schedule_oracle|src/spatial/SwapScheduleOracle.cpp,src/spatial/PathSegmentation.cpp,src/spatial/DatasetProvenance.cpp"
        "path_perturber|src/spatial/PathPerturber.cpp")
    foreach(_nosp_swap_entry IN LISTS _nosp_swap_suites)
        string(REPLACE "|" ";" _nosp_swap_parts "${_nosp_swap_entry}")
        string(REPLACE "," ";" _nosp_swap_parts "${_nosp_swap_parts}")
        list(GET _nosp_swap_parts 0 _nosp_swap_suite)
        list(SUBLIST _nosp_swap_parts 1 -1 _nosp_swap_srcs)
        set(_nosp_swap_test_src "tests/spatial/test_${_nosp_swap_suite}.cpp")
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${_nosp_swap_test_src}")
            add_executable(nosp_${_nosp_swap_suite}_tests
                ${_nosp_swap_test_src}
                tests/NoAllocTestHarness.cpp
                ${_nosp_swap_srcs}
            )
            target_include_directories(nosp_${_nosp_swap_suite}_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
            target_include_directories(nosp_${_nosp_swap_suite}_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
            target_link_libraries(nosp_${_nosp_swap_suite}_tests PRIVATE raylib)
            add_test(NAME ${_nosp_swap_suite} COMMAND nosp_${_nosp_swap_suite}_tests)
            set_tests_properties(${_nosp_swap_suite} PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
        endif()
    endforeach()
endif()

# Idea 26 wave 2 (section M path-weighted trees + cost matrix, bucket, dataset,
# runtime scheduler, nosp_swap_scheduler). The test fixtures load the real
# bunny through SvmSurfaceTestUtil.hpp, hence the svm U1 core sources.
set(_nosp_swap_core_sources
    ${_nosp_svm_u1_core_sources}
    src/spatial/SplitConstrainedBuilder.cpp
    src/spatial/TraversalKernel.cpp
    src/camera/OrbitTrajectory.cpp
    src/camera/ViewpointMetricProfiler.cpp
    src/spatial/DatasetProvenance.cpp
    src/spatial/PathSegmentation.cpp
    src/spatial/PathPerturber.cpp
    src/spatial/PathRaySet.cpp
    src/spatial/PathWeightedBuilder.cpp
    src/spatial/SwapProvenance.cpp
    src/spatial/SegmentCostMatrix.cpp
    src/spatial/FlatBvhSerialize.cpp
    src/spatial/SwapScheduleOracle.cpp
    src/spatial/SwapDataset.cpp
)
list(REMOVE_DUPLICATES _nosp_swap_core_sources)
set(_nosp_swap_core_ready TRUE)
foreach(_nosp_swap_src IN LISTS _nosp_swap_core_sources)
    if(NOT EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${_nosp_swap_src}")
        set(_nosp_swap_core_ready FALSE)
    endif()
endforeach()
if(_nosp_swap_core_ready)
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/SwapSchedulerMain.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/neural/SwapScheduler.cpp"
       AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/SwapBucket.cpp")
        add_executable(nosp_swap_scheduler
            src/tools/SwapSchedulerMain.cpp
            src/tools/PowerStatusWin.cpp
            src/spatial/SwapBucket.cpp
            src/neural/SwapScheduler.cpp
            src/neural/OnnxRuntimeBridge.cpp
            ${_nosp_swap_core_sources}
        )
        target_include_directories(nosp_swap_scheduler PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_swap_scheduler SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_swap_scheduler PRIVATE raylib)
        set_target_properties(nosp_swap_scheduler PROPERTIES
            RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
            RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
            RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
        if(NOSP_HAVE_ONNXRUNTIME)
            target_link_libraries(nosp_swap_scheduler PRIVATE onnxruntime)
            target_compile_definitions(nosp_swap_scheduler PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
        endif()
    endif()

    if(NOSP_BUILD_TESTS)
        foreach(_nosp_swap_suite IN ITEMS
                path_ray_set path_weighted_builder segment_cost_matrix swap_dataset swap_bucket_builder)
            set(_nosp_swap_test_src "tests/spatial/test_${_nosp_swap_suite}.cpp")
            set(_nosp_swap_extra "")
            if(_nosp_swap_suite STREQUAL "swap_bucket_builder")
                set(_nosp_swap_extra src/spatial/SwapBucket.cpp)
            endif()
            if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${_nosp_swap_test_src}"
               AND (NOT _nosp_swap_extra OR EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${_nosp_swap_extra}"))
                add_executable(nosp_${_nosp_swap_suite}_tests
                    ${_nosp_swap_test_src}
                    tests/NoAllocTestHarness.cpp
                    ${_nosp_swap_core_sources}
                    ${_nosp_swap_extra}
                )
                target_include_directories(nosp_${_nosp_swap_suite}_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
                target_include_directories(nosp_${_nosp_swap_suite}_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
                target_link_libraries(nosp_${_nosp_swap_suite}_tests PRIVATE raylib)
                add_test(NAME ${_nosp_swap_suite} COMMAND nosp_${_nosp_swap_suite}_tests)
                set_tests_properties(${_nosp_swap_suite} PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
            endif()
        endforeach()

        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_swap_scheduler.cpp"
           AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/neural/SwapScheduler.cpp"
           AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/SwapBucket.cpp")
            add_executable(nosp_swap_scheduler_tests
                tests/neural/test_swap_scheduler.cpp
                tests/NoAllocTestHarness.cpp
                src/spatial/SwapBucket.cpp
                src/neural/SwapScheduler.cpp
                src/neural/OnnxRuntimeBridge.cpp
                ${_nosp_swap_core_sources}
            )
            target_include_directories(nosp_swap_scheduler_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
            target_include_directories(nosp_swap_scheduler_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
            target_link_libraries(nosp_swap_scheduler_tests PRIVATE raylib)
            if(NOSP_HAVE_ONNXRUNTIME)
                target_link_libraries(nosp_swap_scheduler_tests PRIVATE onnxruntime)
                target_compile_definitions(nosp_swap_scheduler_tests PRIVATE NOSP_ENABLE_ONNXRUNTIME=1)
            endif()
            add_test(NAME swap_scheduler COMMAND nosp_swap_scheduler_tests)
            set_tests_properties(swap_scheduler PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
        endif()
    endif()
endif()

# Idea 178 (path swap re-check, plan_178_path_swap_recheck.md): nosp_x178_swap_cost measures what idea 26 chose
# instead of measuring (ray work in ms, a tree swap in ms: warm load, cold load, GPU upload) and reads the oracle's
# per-run numbers back from a .nospsws dataset. Its sources live in the idea's folder; it reads the swap
# scheduler's files through the same engine sources and changes none of them (the engine never depends on playground/).
set(_nosp_x178_src "${CMAKE_CURRENT_SOURCE_DIR}/playground/178_path_swap_recheck/cpp/src")
if(_nosp_swap_core_ready AND WIN32
   AND EXISTS "${_nosp_x178_src}/nosp_x178_swap_cost.cpp"
   AND EXISTS "${_nosp_x178_src}/x178_win.cpp"
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/SwapBucket.cpp")
    add_executable(nosp_x178_swap_cost
        ${_nosp_x178_src}/nosp_x178_swap_cost.cpp
        ${_nosp_x178_src}/x178_win.cpp
        src/tools/PowerStatusWin.cpp
        src/spatial/SwapBucket.cpp
        ${_nosp_swap_core_sources}
    )
    target_include_directories(nosp_x178_swap_cost PRIVATE
        ${CMAKE_CURRENT_SOURCE_DIR}/include ${CMAKE_CURRENT_SOURCE_DIR}/src/tools ${_nosp_x178_src})
    target_include_directories(nosp_x178_swap_cost SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_x178_swap_cost PRIVATE raylib opengl32)
    set_target_properties(nosp_x178_swap_cost PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
endif()

# cached-partition-buckets: retention matrix (.nosprm), greedy bucket cover,
# and the no-inference BucketPartitionCache (all in nosp_core via the glob).
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/BucketSelectMain.cpp")
    add_executable(nosp_bucket_select src/tools/BucketSelectMain.cpp)
    target_link_libraries(nosp_bucket_select PRIVATE nosp_core)
endif()
if(NOSP_BUILD_TESTS)
    foreach(_nosp_bk IN ITEMS retention_matrix bucket_partition_cache)
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_${_nosp_bk}.cpp")
            add_executable(nosp_${_nosp_bk}_tests tests/spatial/test_${_nosp_bk}.cpp tests/NoAllocTestHarness.cpp)
            target_link_libraries(nosp_${_nosp_bk}_tests PRIVATE nosp_core)
            add_test(NAME ${_nosp_bk} COMMAND nosp_${_nosp_bk}_tests)
        endif()
    endforeach()
endif()

# oriented-bsp-builder Stage 2: the proposer path, the ViewParameterPredictor wiring and
# the controller sink (OrientedBSPWiring in nosp_core via the glob).
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_oriented_bsp_wiring.cpp")
    add_executable(nosp_oriented_bsp_wiring_tests tests/neural/test_oriented_bsp_wiring.cpp tests/NoAllocTestHarness.cpp)
    target_link_libraries(nosp_oriented_bsp_wiring_tests PRIVATE nosp_core)
    add_test(NAME oriented_bsp_wiring COMMAND nosp_oriented_bsp_wiring_tests)
    nosp_register_onnx_test(oriented_bsp_wiring nosp_oriented_bsp_wiring_tests)
endif()

# nosp_cost_basis_audit (headroom-cost-basis-audit `wall-clock-correlation`): times real
# traversal per split family on the bunny and fits Ci/Ct. A timing tool: refuses to run
# on battery. Links nosp_core only; the full-size run stays on the backlog.
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/CostBasisAuditMain.cpp")
    add_executable(nosp_cost_basis_audit
        src/tools/CostBasisAuditMain.cpp
        src/tools/CostBasisAudit.cpp
        src/tools/PowerStatusWin.cpp
    )
    target_link_libraries(nosp_cost_basis_audit PRIVATE nosp_core)
    set_target_properties(nosp_cost_basis_audit PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
    if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_cost_basis_audit.cpp")
        add_executable(nosp_cost_basis_audit_tests
            tests/spatial/test_cost_basis_audit.cpp
            src/tools/CostBasisAudit.cpp
        )
        target_include_directories(nosp_cost_basis_audit_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src/tools)
        target_link_libraries(nosp_cost_basis_audit_tests PRIVATE nosp_core)
        add_test(NAME cost_basis_audit COMMAND nosp_cost_basis_audit_tests)
        set_tests_properties(cost_basis_audit PROPERTIES WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" TIMEOUT 120)
        nosp_register_onnx_test(cost_basis_audit nosp_cost_basis_audit_tests)
        # N: no correlation without timing. --out names a path that is never written.
        add_test(NAME cost_basis_audit_refuses_untimed
            COMMAND nosp_cost_basis_audit --smoke-views 1 --repeats 0
                    --out "${CMAKE_BINARY_DIR}/cost_basis_audit_refused")
        set_tests_properties(cost_basis_audit_refuses_untimed PROPERTIES
            PASS_REGULAR_EXPRESSION "--repeats must be at least 1" TIMEOUT 30)
    endif()
endif()

# asymmetric-split-depth-experiment: per-side depth budgets (SidedSplitBuilder in
# nosp_core) and the (dNear, dFar) sweep CLI; the full-grid sweep is a RUN.
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/DepthBudgetSweepMain.cpp")
    add_executable(nosp_depth_budget_sweep src/tools/DepthBudgetSweepMain.cpp src/tools/MeshCatalog.cpp)
    target_link_libraries(nosp_depth_budget_sweep PRIVATE nosp_core)
    # Playground idea 07 resolves the tool under build/bin like the other flow tools.
    set_target_properties(nosp_depth_budget_sweep PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
endif()
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_depth_budget_sweep.cpp")
    # Mode B, pre-gate verdict, Pareto readout and REPORT.md (header-only pure parts).
    add_executable(nosp_depth_budget_sweep_tests tests/spatial/test_depth_budget_sweep.cpp)
    target_include_directories(nosp_depth_budget_sweep_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_link_libraries(nosp_depth_budget_sweep_tests PRIVATE nosp_warnings)
    add_test(NAME depth_budget_sweep COMMAND nosp_depth_budget_sweep_tests)
    if(TARGET nosp_depth_budget_sweep)
        add_test(NAME depth_budget_sweep_cli
            COMMAND ${CMAKE_COMMAND} "-DSWEEP=$<TARGET_FILE:nosp_depth_budget_sweep>"
                "-DOUT=${CMAKE_BINARY_DIR}/depth_budget_sweep_cli"
                -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/depth_budget_sweep_cli.cmake")
        set_tests_properties(depth_budget_sweep_cli PROPERTIES TIMEOUT 120 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_sided_split_builder.cpp")
    add_executable(nosp_sided_split_tests tests/spatial/test_sided_split_builder.cpp)
    target_link_libraries(nosp_sided_split_tests PRIVATE nosp_core)
    add_test(NAME sided_split_builder COMMAND nosp_sided_split_tests)
    set_tests_properties(sided_split_builder PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

# partitioner-gradient gate1-tournament: RunGate1 rules on a hand-computed table.
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_gradient_tournament.cpp")
    add_executable(nosp_gradient_tournament_tests tests/spatial/test_gradient_tournament.cpp)
    target_link_libraries(nosp_gradient_tournament_tests PRIVATE nosp_core)
    add_test(NAME gradient_tournament COMMAND nosp_gradient_tournament_tests)
endif()

# multi-distance-orbit-sampling runtime-encoder-parity-m3: EncodePose7 vs the
# Python training normalization on 100 multi-distance poses (fixture).
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_pose7_parity.cpp")
    add_executable(nosp_pose7_parity_tests tests/neural/test_pose7_parity.cpp)
    target_link_libraries(nosp_pose7_parity_tests PRIVATE nosp_core)
    add_test(NAME pose7_parity COMMAND nosp_pose7_parity_tests)
    set_tests_properties(pose7_parity PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

# interactive-app-shell: key table, camera modes, pose-delta gate, resize
# (AppShellState in nosp_core via the glob) + a smoke of nosp_app itself.
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/test_app_shell_state.cpp")
    add_executable(nosp_app_shell_state_tests tests/render/test_app_shell_state.cpp)
    target_link_libraries(nosp_app_shell_state_tests PRIVATE nosp_core)
    add_test(NAME app_shell_state COMMAND nosp_app_shell_state_tests)
endif()
if(NOSP_BUILD_TESTS AND TARGET nosp_app)
    add_test(NAME nosp_app_smoke COMMAND nosp_app --smoke 30)
    set_tests_properties(nosp_app_smoke PROPERTIES
        LABELS "smoke;gui" PASS_REGULAR_EXPRESSION "SMOKE OK" TIMEOUT 60
        WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

# gaussian-splat-view-culling splat-smooth-path-b1: nearest held-out pose for
# the B1 baseline (header-only helper used by nosp_splat_datagen --eval).
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_splat_pose_neighbour.cpp")
    add_executable(nosp_splat_pose_neighbour_tests tests/spatial/test_splat_pose_neighbour.cpp)
    target_include_directories(nosp_splat_pose_neighbour_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_link_libraries(nosp_splat_pose_neighbour_tests PRIVATE nosp_warnings)
    add_test(NAME splat_pose_neighbour COMMAND nosp_splat_pose_neighbour_tests)
endif()

# onion-operational-inference-layer: speculative inference queue, online
# self-healing verifier, and the four-path gate / tier simulator (no mesh, no
# ONNX; the oracle-scored tool stays nosp_operational_benchmark).
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_speculative_queue.cpp")
    add_executable(nosp_speculative_queue_tests tests/neural/test_speculative_queue.cpp tests/NoAllocTestHarness.cpp)
    target_link_libraries(nosp_speculative_queue_tests PRIVATE nosp_core)
    add_test(NAME speculative_queue COMMAND nosp_speculative_queue_tests)
endif()
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_online_verifier.cpp")
    add_executable(nosp_online_verifier_tests tests/neural/test_online_verifier.cpp)
    target_link_libraries(nosp_online_verifier_tests PRIVATE nosp_core)
    add_test(NAME online_verifier COMMAND nosp_online_verifier_tests)
endif()
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/OperationalGateSim.cpp")
    add_executable(nosp_operational_gate_sim src/tools/OperationalGateSim.cpp)
    target_link_libraries(nosp_operational_gate_sim PRIVATE nosp_core)
    if(NOSP_BUILD_TESTS)
        add_test(NAME operational_gate_sim_smoke COMMAND nosp_operational_gate_sim --smoke)
        set_tests_properties(operational_gate_sim_smoke PROPERTIES LABELS smoke)
    endif()
endif()

# runtime-latency-zero-alloc-bridge sub-frame-refit-criterion: the named counted
# kernel (SubFrameRefit in nosp_core) + its bench CLI (the timing run is a RUN).
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/subframe_refit_bench.cpp")
    add_executable(nosp_subframe_refit_bench tools/bench/subframe_refit_bench.cpp)
    target_link_libraries(nosp_subframe_refit_bench PRIVATE nosp_core)
    if(NOSP_BUILD_TESTS)
        add_test(NAME subframe_refit_bench_smoke COMMAND nosp_subframe_refit_bench --smoke)
        set_tests_properties(subframe_refit_bench_smoke PROPERTIES LABELS smoke WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_subframe_refit.cpp")
    add_executable(nosp_subframe_refit_tests tests/neural/test_subframe_refit.cpp tests/NoAllocTestHarness.cpp)
    target_link_libraries(nosp_subframe_refit_tests PRIVATE nosp_core)
    add_test(NAME subframe_refit COMMAND nosp_subframe_refit_tests)
endif()

# runtime-latency-zero-alloc-bridge: frame-boundary tearing test (300 scripted
# frames vs the oracle on the active tree) and the break-even model.
if(NOSP_BUILD_TESTS)
    foreach(_nosp_lat IN ITEMS double_buffer_tearing bunny_latency_model)
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_${_nosp_lat}.cpp")
            add_executable(nosp_${_nosp_lat}_tests tests/neural/test_${_nosp_lat}.cpp)
            target_link_libraries(nosp_${_nosp_lat}_tests PRIVATE nosp_core)
            add_test(NAME ${_nosp_lat} COMMAND nosp_${_nosp_lat}_tests)
        endif()
    endforeach()
endif()

# partitioner-gradient-algorithm-depth: depth ladders, Gate D audit, pair pruner
# (DepthLadder / DepthAudit / PairPruner in nosp_core via the glob).
if(NOSP_BUILD_TESTS)
    foreach(_nosp_pg2 IN ITEMS depth_ladder gate_d_and_pruner)
        if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_${_nosp_pg2}.cpp")
            add_executable(nosp_${_nosp_pg2}_tests tests/spatial/test_${_nosp_pg2}.cpp)
            target_link_libraries(nosp_${_nosp_pg2}_tests PRIVATE nosp_core)
            add_test(NAME ${_nosp_pg2} COMMAND nosp_${_nosp_pg2}_tests)
        endif()
    endforeach()
endif()

# partitioner-gradient switch-controller-and-index: StructureSwitchController +
# lookup predictor + GradientSwitchIndex (all in nosp_core via the glob).
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_structure_switch_controller.cpp")
    add_executable(nosp_structure_switch_controller_tests
        tests/neural/test_structure_switch_controller.cpp tests/NoAllocTestHarness.cpp)
    target_link_libraries(nosp_structure_switch_controller_tests PRIVATE nosp_core)
    add_test(NAME structure_switch_controller COMMAND nosp_structure_switch_controller_tests)
endif()

# onion-operational-inference-layer: anisotropic radius map (.nospanr), velocity
# gate and tier decision (AnisotropicRadiusMap.cpp in nosp_core via the glob).
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_anisotropic_radius_map.cpp")
    add_executable(nosp_anisotropic_radius_map_tests
        tests/neural/test_anisotropic_radius_map.cpp tests/NoAllocTestHarness.cpp)
    target_link_libraries(nosp_anisotropic_radius_map_tests PRIVATE nosp_core)
    add_test(NAME anisotropic_radius_map COMMAND nosp_anisotropic_radius_map_tests)
endif()

# partitioner-gradient: `nosp_runtime_replay --predictor gradient` library path
# (GradientReplay in nosp_core) + the opt-in ComparisonHarness factory.
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_gradient_replay.cpp")
    add_executable(nosp_gradient_replay_tests tests/neural/test_gradient_replay.cpp)
    target_link_libraries(nosp_gradient_replay_tests PRIVATE nosp_core)
    add_test(NAME gradient_replay COMMAND nosp_gradient_replay_tests)
endif()
if(NOSP_BUILD_TESTS AND TARGET nosp_runtime_replay AND TARGET nosp_partitioner_gradient)
    add_test(NAME gradient_replay_cli
        COMMAND "${CMAKE_COMMAND}" "-DGRADIENT=$<TARGET_FILE:nosp_partitioner_gradient>"
                "-DREPLAY=$<TARGET_FILE:nosp_runtime_replay>" "-DOUT=${CMAKE_BINARY_DIR}/gradient_replay_cli"
                -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/gradient_replay_cli.cmake")
    set_tests_properties(gradient_replay_cli PROPERTIES TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

# view-conditioned-parameter-predictor five-baseline-benchmark: idea 16's pure flow
# pieces (family-3 normals, snapping, label targets, features) on a synthetic fixture.
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/16_view_conditioned_parameter_predictor/tests/test_oriented_bunny.py")
    add_test(NAME idea16_oriented_bunny_py
        COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe" -m pytest -q
                "${CMAKE_CURRENT_SOURCE_DIR}/playground/16_view_conditioned_parameter_predictor/tests")
    set_tests_properties(idea16_oriented_bunny_py PROPERTIES TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

# partitioner-gradient-algorithm-depth model5-train-export-runtime: the pair decoder
# (AlgoDepthDecoder in nosp_core) + the algo_depth trainer / exporter pytest.
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_algo_depth_decoder.cpp")
    add_executable(nosp_algo_depth_decoder_tests
        tests/neural/test_algo_depth_decoder.cpp tests/NoAllocTestHarness.cpp)
    target_link_libraries(nosp_algo_depth_decoder_tests PRIVATE nosp_core)
    add_test(NAME algo_depth_decoder COMMAND nosp_algo_depth_decoder_tests)
endif()
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/tests/test_algo_depth.py")
    add_test(NAME algo_depth_training
        COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe" -m pytest -q
                "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/tests/test_algo_depth.py")
    set_tests_properties(algo_depth_training PROPERTIES TIMEOUT 300
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/tools/training")
endif()

# partitioner-gradient-algorithm-depth pair-collection: records v2 loader (C++)
# and the --pairs / --depth-audit / v1-identity pytest on the real binary.
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_records_v2_loader.cpp")
    add_executable(nosp_records_v2_loader_tests tests/neural/test_records_v2_loader.cpp)
    target_link_libraries(nosp_records_v2_loader_tests PRIVATE nosp_core)
    add_test(NAME records_v2_loader COMMAND nosp_records_v2_loader_tests)
endif()
if(NOSP_BUILD_TESTS AND TARGET nosp_partitioner_gradient
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/tests/test_gradient_pairs.py")
    add_test(NAME gradient_pairs_pytest
        COMMAND "${CMAKE_COMMAND}" -E env "NOSP_PARTITIONER_GRADIENT_EXE=$<TARGET_FILE:nosp_partitioner_gradient>"
                "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe" -m pytest -q
                "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/tests/test_gradient_pairs.py")
    set_tests_properties(gradient_pairs_pytest PROPERTIES TIMEOUT 600 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

# playground-issue-idea-10 robustness audit: reproduction formula + bootstrap CI
# determinism of tools/bench/gradient_level_robustness.py on a synthetic records file.
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/tests/test_gradient_level_robustness.py")
    add_test(NAME gradient_level_robustness_py
        COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe" -m pytest -q
                "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench/tests/test_gradient_level_robustness.py")
    set_tests_properties(gradient_level_robustness_py PROPERTIES TIMEOUT 300
        WORKING_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/tools/bench")
endif()

# onion-knn-prototype-solver outcome-similarity: symmetric rho >= 0.97 graph (CSR,
# components, kept coverage) behind `nosp_knn_prototype condense --similarity-csv`.
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_outcome_similarity.cpp")
    add_executable(nosp_outcome_similarity_tests tests/spatial/test_outcome_similarity.cpp)
    target_link_libraries(nosp_outcome_similarity_tests PRIVATE nosp_core)
    add_test(NAME outcome_similarity COMMAND nosp_outcome_similarity_tests)
endif()

# ablation-study-matrix: ray-grid / orientation / stabilizer arms (model-free; the
# measurements are a RUN, commands in plan_ablation_study_matrix.md section 8).
if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/src/tools/AblationArmsMain.cpp")
    add_executable(nosp_ablation_arms src/tools/AblationArmsMain.cpp)
    target_link_libraries(nosp_ablation_arms PRIVATE nosp_core)
endif()
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_ablation_arms.cpp")
    add_executable(nosp_ablation_arms_tests tests/neural/test_ablation_arms.cpp)
    target_link_libraries(nosp_ablation_arms_tests PRIVATE nosp_core)
    add_test(NAME ablation_arms COMMAND nosp_ablation_arms_tests)
    set_tests_properties(ablation_arms PROPERTIES TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

# onion-knn-prototype-solver: `nosp_runtime_replay --predictor knn-proto`
# (KnnProtoReplay in nosp_core) + refusal CLI checks.
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_knn_proto_replay.cpp")
    add_executable(nosp_knn_proto_replay_tests tests/neural/test_knn_proto_replay.cpp)
    target_link_libraries(nosp_knn_proto_replay_tests PRIVATE nosp_core)
    add_test(NAME knn_proto_replay COMMAND nosp_knn_proto_replay_tests)
    set_tests_properties(knn_proto_replay PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()
if(NOSP_BUILD_TESTS AND TARGET nosp_runtime_replay)
    add_test(NAME knn_proto_replay_cli
        COMMAND "${CMAKE_COMMAND}" "-DREPLAY=$<TARGET_FILE:nosp_runtime_replay>"
                "-DOUT=${CMAKE_BINARY_DIR}/knn_proto_replay_cli"
                -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/knn_proto_replay_cli.cmake")
    set_tests_properties(knn_proto_replay_cli PROPERTIES TIMEOUT 120 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

# cached-partition-buckets bucket-partition-cache: .nospbkt codec (Save / Load).
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/spatial/test_bucket_partition_file.cpp")
    add_executable(nosp_bucket_partition_file_tests tests/spatial/test_bucket_partition_file.cpp)
    target_link_libraries(nosp_bucket_partition_file_tests PRIVATE nosp_core)
    add_test(NAME bucket_partition_file COMMAND nosp_bucket_partition_file_tests)
endif()
# plane-validity-radius-heatmap path-test + cached-partition-buckets heldout-and-paths:
# `nosp_runtime_replay --predictor oracle --refit-gate ...` and `--predictor buckets`.
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/test_refit_gate.cpp")
    add_executable(nosp_refit_gate_tests tests/neural/test_refit_gate.cpp)
    target_link_libraries(nosp_refit_gate_tests PRIVATE nosp_core)
    add_test(NAME refit_gate COMMAND nosp_refit_gate_tests)
    set_tests_properties(refit_gate PROPERTIES TIMEOUT 120 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    if(TARGET nosp_runtime_replay AND TARGET nosp_validity_heatmap AND TARGET nosp_datagen AND TARGET nosp_bucket_select)
        add_test(NAME refit_gate_replay_cli
            COMMAND "${CMAKE_COMMAND}" "-DREPLAY=$<TARGET_FILE:nosp_runtime_replay>"
                "-DHEATMAP=$<TARGET_FILE:nosp_validity_heatmap>" "-DDATAGEN=$<TARGET_FILE:nosp_datagen>"
                "-DSELECT=$<TARGET_FILE:nosp_bucket_select>" "-DOUT=${CMAKE_BINARY_DIR}/refit_gate_replay_cli"
                -P "${CMAKE_CURRENT_SOURCE_DIR}/tests/neural/refit_gate_replay_cli.cmake")
        set_tests_properties(refit_gate_replay_cli PROPERTIES TIMEOUT 300 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe"
   AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/tests/test_buckets.py")
    add_test(NAME plot_buckets_pytest
        COMMAND "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/.venv/Scripts/python.exe" -m pytest -q
                "${CMAKE_CURRENT_SOURCE_DIR}/tools/training/tests/test_buckets.py")
    set_tests_properties(plot_buckets_pytest PROPERTIES TIMEOUT 120 WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
endif()

# frame-plateau-diagnosis + cross-gpu-transfer-benchmark: pure flag parsing,
# frame-time histogram and 1 % / 0.1 % low helpers (header-only).
if(NOSP_BUILD_TESTS AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/tests/render/test_frame_diagnostics.cpp")
    add_executable(nosp_frame_diagnostics_tests tests/render/test_frame_diagnostics.cpp)
    target_link_libraries(nosp_frame_diagnostics_tests PRIVATE nosp_warnings)
    add_test(NAME frame_diagnostics COMMAND nosp_frame_diagnostics_tests)
endif()

# path-specialized-partition: nosp_path_tree (write-path / build / verify) and the
# .nosppt codec; reuses the idea-26 swap core sources (path rays, builder, bunny).
if(_nosp_swap_core_ready)
    add_executable(nosp_path_tree
        src/tools/PathTreeMain.cpp
        src/spatial/PathTreeFile.cpp
        ${_nosp_swap_core_sources})
    target_include_directories(nosp_path_tree PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
    target_include_directories(nosp_path_tree SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
    target_link_libraries(nosp_path_tree PRIVATE raylib)
    set_target_properties(nosp_path_tree PROPERTIES
        RUNTIME_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_DEBUG "${CMAKE_BINARY_DIR}/bin"
        RUNTIME_OUTPUT_DIRECTORY_RELEASE "${CMAKE_BINARY_DIR}/bin")
    if(NOSP_BUILD_TESTS)
        add_executable(nosp_path_tree_file_tests
            tests/spatial/test_path_tree_file.cpp
            src/spatial/PathTreeFile.cpp
            ${_nosp_swap_core_sources})
        target_include_directories(nosp_path_tree_file_tests PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/include)
        target_include_directories(nosp_path_tree_file_tests SYSTEM PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/external)
        target_link_libraries(nosp_path_tree_file_tests PRIVATE raylib)
        add_test(NAME path_tree_file COMMAND nosp_path_tree_file_tests)
        set_tests_properties(path_tree_file PROPERTIES WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}")
    endif()
endif()
# ---- end idea 26 ----

# Playground idea 34 (directional-scene-buckets): all of its code lives under the
# idea folder (namespace nosp::dsb, library dsb_core); this is the only edit
# outside it (plan_directional_scene_buckets.md Stage 1, Item 1).
option(NOSP_BUILD_PLAYGROUND_DSB "Build playground idea 34 (directional scene buckets)" ON)
if(NOSP_BUILD_PLAYGROUND_DSB AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/34_directional_scene_buckets/cpp/CMakeLists.txt")
    add_subdirectory(playground/34_directional_scene_buckets/cpp)
endif()

# Playground idea 36 (onion-kmedoids-prototype-solver, a variant of idea 32): all of its
# code lives under the idea folder (namespace nosp::onionkm); this is the only edit outside it.
option(NOSP_BUILD_PLAYGROUND_ONIONKM "Build playground idea 36 (onion k-medoids prototype solver)" ON)
if(NOSP_BUILD_PLAYGROUND_ONIONKM AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/36_onion_kmedoids_prototype_solver/cpp/CMakeLists.txt")
    add_subdirectory(playground/36_onion_kmedoids_prototype_solver/cpp)
endif()

# Playground idea 35 (kmeans-bucket-gate): all of its code lives under the idea
# folder (namespace nosp::kbg, library kbg_core); it links idea 34's dsb_core and
# edits nothing there. This is the only edit outside the folder
# (plan_kmeans_bucket_gate.md Stage 1, Item 1).
option(NOSP_BUILD_PLAYGROUND_KBG "Build playground idea 35 (k-means bucket gate)" ON)
if(NOSP_BUILD_PLAYGROUND_KBG AND TARGET dsb_core AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/35_kmeans_bucket_gate/cpp/CMakeLists.txt")
    add_subdirectory(playground/35_kmeans_bucket_gate/cpp)
endif()

# Playground idea 37 (per-instance-view-bucket): all of its code lives under the idea
# folder (namespace nosp::pivb, library pivb_core); it links idea 34's dsb_core and
# edits nothing there. This is the only edit outside the folder
# (plan_per_instance_view_bucket.md Stage 1, Item 1).
option(NOSP_BUILD_PLAYGROUND_PIVB "Build playground idea 37 (per-instance view bucket)" ON)
if(NOSP_BUILD_PLAYGROUND_PIVB AND TARGET dsb_core AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/37_per_instance_view_bucket/cpp/CMakeLists.txt")
    add_subdirectory(playground/37_per_instance_view_bucket/cpp)
endif()

# Playground idea 38 (recursive-node-wise-with-view-selection): all of its code lives under
# the idea folder (namespace nosp::x38, library x38_core); it links nosp_core and edits
# nothing there. This is the only edit outside the folder.
option(NOSP_BUILD_PLAYGROUND_X38 "Build playground idea 38 (recursive node-wise with view selection)" ON)
if(NOSP_BUILD_PLAYGROUND_X38 AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/38_recursive_node_wise_with_view_selection/cpp/CMakeLists.txt")
    add_subdirectory(playground/38_recursive_node_wise_with_view_selection/cpp)
endif()

# Playground idea 39 (recursive-node-wise-adaptive-depth): all of its code lives under the
# idea folder (namespace nosp::x39, library x39_core); it links idea 38's x38_core and edits
# nothing there. This is the only edit outside the folder.
option(NOSP_BUILD_PLAYGROUND_X39 "Build playground idea 39 (recursive node-wise adaptive depth)" ON)
if(NOSP_BUILD_PLAYGROUND_X39 AND TARGET x38_core AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/39_recursive_node_wise_adaptive_depth/cpp/CMakeLists.txt")
    add_subdirectory(playground/39_recursive_node_wise_adaptive_depth/cpp)
endif()

# Playground idea 41 (recursive-node-wise-with-memory): all of its code lives under the idea
# folder (namespace nosp::x41, library x41_core); it links ideas 38 and 39's libraries and edits
# nothing there. This is the only edit outside the folder.
option(NOSP_BUILD_PLAYGROUND_X41 "Build playground idea 41 (recursive node-wise with memory)" ON)
if(NOSP_BUILD_PLAYGROUND_X41 AND TARGET x39_core AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/41_recursive_node_wise_with_memory/cpp/CMakeLists.txt")
    add_subdirectory(playground/41_recursive_node_wise_with_memory/cpp)
endif()

# Playground idea 47 (hybrid-global-local-split): all of its code lives under the idea folder
# (namespace nosp::spatial::hgl, library hgl_core); its tests link idea 38's x38_core for the
# ray parity check and edit nothing there. This is the only edit outside the folder.
option(NOSP_BUILD_PLAYGROUND_X47 "Build playground idea 47 (hybrid global local split)" ON)
if(NOSP_BUILD_PLAYGROUND_X47 AND TARGET x38_core AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/47_hybrid_global_local_split/cpp/CMakeLists.txt")
    add_subdirectory(playground/47_hybrid_global_local_split/cpp)
endif()

# Playground idea 52 (frustum-cell-node-wise): all of its code lives under the idea folder
# (namespace nosp::spatial::fcn, library fcn_core); it links idea 39's x39_core and edits
# nothing there. This is the only edit outside the folder.
option(NOSP_BUILD_PLAYGROUND_X52 "Build playground idea 52 (frustum cell node-wise)" ON)
if(NOSP_BUILD_PLAYGROUND_X52 AND TARGET x39_core AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/52_frustum_cell_node_wise/cpp/CMakeLists.txt")
    add_subdirectory(playground/52_frustum_cell_node_wise/cpp)
endif()

# Playground idea 54 (uncertainty-ensemble-vote): all of its code lives under the idea folder
# (one tool, uev_node_sweep, linking nosp_core). This is the only edit outside the folder.
option(NOSP_BUILD_PLAYGROUND_X54 "Build playground idea 54 (uncertainty ensemble vote)" ON)
if(NOSP_BUILD_PLAYGROUND_X54 AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/54_uncertainty_ensemble_vote/cpp/CMakeLists.txt")
    add_subdirectory(playground/54_uncertainty_ensemble_vote/cpp)
endif()

# Playground idea 55 (speed-quality-pareto-policy): all of its code lives under the idea folder
# (one tool, spp_build_timer, linking nosp_core). This is the only edit outside the folder.
option(NOSP_BUILD_PLAYGROUND_X55 "Build playground idea 55 (speed quality pareto policy)" ON)
if(NOSP_BUILD_PLAYGROUND_X55 AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/55_speed_quality_pareto_policy/cpp/CMakeLists.txt")
    add_subdirectory(playground/55_speed_quality_pareto_policy/cpp)
endif()

# Playground idea 58 (classifier wall clock): idea-local C++ under its own folder
# (one tool, cwc_arm_timer, linking nosp_core). This is the only edit outside the folder.
option(NOSP_BUILD_PLAYGROUND_X58 "Build playground idea 58 (classifier wall clock)" ON)
if(NOSP_BUILD_PLAYGROUND_X58 AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/58_classifier_wall_clock/cpp/CMakeLists.txt")
    add_subdirectory(playground/58_classifier_wall_clock/cpp)
endif()

# Playground idea 62 (classifier on re-jittered rays): idea-local C++ under its own folder
# (one tool, rjr_scorer, linking nosp_core). This is the only edit outside the folder.
option(NOSP_BUILD_PLAYGROUND_X62 "Build playground idea 62 (classifier on re-jittered rays)" ON)
if(NOSP_BUILD_PLAYGROUND_X62 AND EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/playground/62_classifier_rejittered_rays/cpp/CMakeLists.txt")
    add_subdirectory(playground/62_classifier_rejittered_rays/cpp)
endif()

# =============================================================================
# Additive example fragments (plan_example_step_player_framework.md,
# plan_pipeline_stage_examples.md)
# =============================================================================
# Each file in cmake/examples/ is an independent, optional fragment that
# registers its own targets and tests. Fragments are included by glob so a new
# example never has to edit this file, and a fragment that does not exist yet
# simply contributes nothing. They are included here -- after the demo block
# (which defines nosp_add_example), after the test block, and before the
# link-dependency guard below, so the guard scans their targets too.
file(GLOB _nosp_example_fragments CONFIGURE_DEPENDS
    "${CMAKE_CURRENT_SOURCE_DIR}/cmake/examples/*.cmake")
foreach(_nosp_fragment IN LISTS _nosp_example_fragments)
    include("${_nosp_fragment}")
endforeach()

# =============================================================================
# First-party warning-flags attachment sweep + guard
# (strict-warning-flags-enforcement)
# =============================================================================
# Every first-party target in THIS directory scope must link nosp_warnings
# PRIVATE. Targets created through nosp_add_example() already attach it inside
# the helper (cmake/NospExamples.cmake); this sweep catches everything else --
# nosp_app, nosp_benchmark, every nosp_*_tests executable, the tool CLIs and any
# raw add_executable()/add_library() in the cmake/examples/*.cmake fragments --
# so no first-party target can silently compile without the policy documented
# above. It runs after the fragment glob, so fragment targets are covered too,
# and it prints the complete attachment list at configure time (audit trail).
#
# The sweep only ever enumerates targets declared in THIS directory scope:
# fetched subprojects (raylib, Google Benchmark, Tracy) live in their own
# directory scopes and are never listed here, which is exactly what keeps the
# first-party flags out of third-party builds.
get_property(_nosp_first_party_targets DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
             PROPERTY BUILDSYSTEM_TARGETS)

set(_nosp_warn_attached "")
foreach(_nosp_fp_tgt IN LISTS _nosp_first_party_targets)
    if(_nosp_fp_tgt STREQUAL "nosp_warnings")
        continue()
    endif()
    get_target_property(_nosp_fp_type "${_nosp_fp_tgt}" TYPE)
    if(NOT _nosp_fp_type STREQUAL "EXECUTABLE"
       AND NOT _nosp_fp_type STREQUAL "STATIC_LIBRARY"
       AND NOT _nosp_fp_type STREQUAL "SHARED_LIBRARY"
       AND NOT _nosp_fp_type STREQUAL "MODULE_LIBRARY"
       AND NOT _nosp_fp_type STREQUAL "OBJECT_LIBRARY")
        continue()
    endif()
    get_target_property(_nosp_fp_links "${_nosp_fp_tgt}" LINK_LIBRARIES)
    if(NOT _nosp_fp_links OR NOT "nosp_warnings" IN_LIST _nosp_fp_links)
        target_link_libraries("${_nosp_fp_tgt}" PRIVATE nosp_warnings)
    endif()
    # MSVC C4127 ("conditional expression is constant") fires on every CHECK() of a
    # compile-time fact (sizeof, offsetof, constants), which the hand-rolled test
    # macros do on purpose. Scoped to targets that compile tests/ sources; src/ code
    # keeps C4127 through nosp_app and the tools.
    if(MSVC)
        get_target_property(_nosp_fp_srcs "${_nosp_fp_tgt}" SOURCES)
        if(_nosp_fp_srcs MATCHES "(^|;|/)tests/")
            target_compile_options("${_nosp_fp_tgt}" PRIVATE /wd4127)
        endif()
    endif()
    list(APPEND _nosp_warn_attached "${_nosp_fp_tgt}")
endforeach()
list(SORT _nosp_warn_attached)
list(REMOVE_DUPLICATES _nosp_warn_attached)
list(LENGTH _nosp_warn_attached _nosp_warn_count)
string(REPLACE ";" " " _nosp_warn_attached_pretty "${_nosp_warn_attached}")
message(STATUS
    "NOSP: nosp_warnings attached to ${_nosp_warn_count} first-party targets: "
    "${_nosp_warn_attached_pretty}")

# Guard, evaluated at the END of this directory's processing (after every
# fragment and every deferred call has run): any first-party target that exists
# by then without nosp_warnings is a configuration error -- the same
# fail-loudly philosophy as the entry-point and link-dependency guards above.
function(_nosp_warning_flags_guard)
    get_property(_nosp_guard_targets DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
                 PROPERTY BUILDSYSTEM_TARGETS)
    set(_nosp_guard_missing "")
    foreach(_nosp_guard_tgt IN LISTS _nosp_guard_targets)
        if(_nosp_guard_tgt STREQUAL "nosp_warnings")
            continue()
        endif()
        get_target_property(_nosp_guard_type "${_nosp_guard_tgt}" TYPE)
        if(NOT _nosp_guard_type STREQUAL "EXECUTABLE"
           AND NOT _nosp_guard_type STREQUAL "STATIC_LIBRARY"
           AND NOT _nosp_guard_type STREQUAL "SHARED_LIBRARY"
           AND NOT _nosp_guard_type STREQUAL "MODULE_LIBRARY"
           AND NOT _nosp_guard_type STREQUAL "OBJECT_LIBRARY")
            continue()
        endif()
        get_target_property(_nosp_guard_links "${_nosp_guard_tgt}" LINK_LIBRARIES)
        if(NOT _nosp_guard_links OR NOT "nosp_warnings" IN_LIST _nosp_guard_links)
            list(APPEND _nosp_guard_missing "${_nosp_guard_tgt}")
        endif()
    endforeach()
    if(_nosp_guard_missing)
        string(REPLACE ";" ", " _nosp_guard_missing_pretty "${_nosp_guard_missing}")
        message(FATAL_ERROR
            "NOSP warning-flags guard: first-party target(s) compiled without "
            "nosp_warnings: ${_nosp_guard_missing_pretty}. Every first-party "
            "target must link nosp_warnings PRIVATE (see the warning-policy "
            "block near the options in CMakeLists.txt) so the "
            "'zero warnings under MSVC /W4 and Clang -Wall -Wextra' criterion "
            "is enforced on it.")
    endif()
endfunction()
cmake_language(DEFER DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
               CALL _nosp_warning_flags_guard)

# =============================================================================
# Link-dependency guard (link-dependency-guard)
# =============================================================================
# MinGW/CMake link whole object files: when a translation unit calls out-of-line
# into another module, EVERY target that compiles that TU must also compile the
# module providing the symbols -- whether or not it calls the offending function.
# The failure mode this guards against is the one this codebase hit once: keeping
# such call sites `inline` in a header so the dependency never lands in the TU's
# object file. That makes the build graph silently wrong and the breakage only
# surfaces in whichever TU happens to instantiate the inline.
#
# NOSP_MODULE_LINK_DEPS records the real module edges as "trigger|required" pairs
# (basenames; multiple requirements are comma-separated). The loop below fails
# configuration if any target compiles a trigger without one of its required
# companions, so a translation unit cannot silently acquire an out-of-line call
# to a module it does not link. Add a row whenever a new cross-module call is
# introduced; delete a row only when the call is gone.
set(NOSP_MODULE_LINK_DEPS
    # PartitionGizmo.cpp calls ClampViewDepthT / ComputeViewDepthInterval /
    # BuildViewDepthSplit / ViewDepthInterval::DepthAt (ViewAlignedSplitter.cpp),
    # which itself calls MeshSplitter::ComputeStats / ClassifyTriangles.
    "src/render/PartitionGizmo.cpp|src/spatial/ViewAlignedSplitter.cpp,src/spatial/MeshSplitter.cpp"
    # ViewAlignedSplitter.cpp calls into MeshSplitter.cpp directly.
    "src/spatial/ViewAlignedSplitter.cpp|src/spatial/MeshSplitter.cpp"
    # hierarchical-collector-integration: BatchDataCollector.cpp writes the
    # optional --hier sidecar (labeler + NOSPHIE exporter).
    "src/spatial/BatchDataCollector.cpp|src/spatial/HierarchicalLabeler.cpp,src/spatial/HierarchicalDatasetExporter.cpp"
    # neural-index-real-predictor: labeler / oracle module dependencies.
    "src/spatial/InstanceCullingLabeler.cpp|src/render/FrustumExtractor.cpp"
    "src/spatial/OracleSplitPredictor.cpp|src/neural/PoseTensorEncoder.cpp,src/spatial/NOSPNeuralIndex.cpp,src/spatial/InstanceCullingLabeler.cpp"
)

# Every target that compiles BatchDataCollector.cpp also needs the two --hier
# sidecar sources; added here once (after all targets exist) instead of in ~15
# per-target lists. Comparison by basename, as the guard below does.
get_property(_nosp_hier_sweep_targets DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}" PROPERTY BUILDSYSTEM_TARGETS)
foreach(_nosp_t IN LISTS _nosp_hier_sweep_targets)
    get_target_property(_nosp_t_srcs "${_nosp_t}" SOURCES)
    if(NOT _nosp_t_srcs OR _nosp_t STREQUAL "nosp_core")
        continue()
    endif()
    set(_nosp_t_names "")
    foreach(_nosp_s IN LISTS _nosp_t_srcs)
        get_filename_component(_nosp_sn "${_nosp_s}" NAME)
        list(APPEND _nosp_t_names "${_nosp_sn}")
    endforeach()
    if("BatchDataCollector.cpp" IN_LIST _nosp_t_names)
        foreach(_nosp_need HierarchicalLabeler.cpp HierarchicalDatasetExporter.cpp)
            if(NOT _nosp_need IN_LIST _nosp_t_names)
                target_sources("${_nosp_t}" PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/${_nosp_need}")
            endif()
        endforeach()
    endif()
    # neural-index-real-predictor: NOSPNeuralIndex.cpp encodes the pose
    # (PoseTensorEncoder) for its injected predictor; DominantAxisIndex is the
    # extracted heuristic baseline its old callers now use.
    if("NOSPNeuralIndex.cpp" IN_LIST _nosp_t_names)
        if(NOT "DominantAxisIndex.cpp" IN_LIST _nosp_t_names)
            target_sources("${_nosp_t}" PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src/spatial/DominantAxisIndex.cpp")
        endif()
        if(NOT "PoseTensorEncoder.cpp" IN_LIST _nosp_t_names)
            target_sources("${_nosp_t}" PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src/neural/PoseTensorEncoder.cpp")
        endif()
    endif()
endforeach()

get_property(_nosp_linkguard_targets DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
             PROPERTY BUILDSYSTEM_TARGETS)

foreach(_nosp_rule IN LISTS NOSP_MODULE_LINK_DEPS)
    string(REPLACE "|" ";" _nosp_rule_parts "${_nosp_rule}")
    list(GET _nosp_rule_parts 0 _nosp_trigger_path)
    list(GET _nosp_rule_parts 1 _nosp_requires_csv)
    string(REPLACE "," ";" _nosp_requires "${_nosp_requires_csv}")
    get_filename_component(_nosp_trigger "${_nosp_trigger_path}" NAME)

    foreach(_nosp_tgt IN LISTS _nosp_linkguard_targets)
        get_target_property(_nosp_srcs "${_nosp_tgt}" SOURCES)
        if(NOT _nosp_srcs)
            continue()
        endif()

        # Compare by basename: NOSP_CORE_SOURCES entries are absolute while the
        # per-target add_executable lists use repo-relative paths.
        set(_nosp_src_names "")
        foreach(_nosp_s IN LISTS _nosp_srcs)
            get_filename_component(_nosp_sn "${_nosp_s}" NAME)
            list(APPEND _nosp_src_names "${_nosp_sn}")
        endforeach()

        if(NOT _nosp_trigger IN_LIST _nosp_src_names)
            continue()
        endif()

        foreach(_nosp_req_path IN LISTS _nosp_requires)
            get_filename_component(_nosp_req "${_nosp_req_path}" NAME)
            if(NOT _nosp_req IN_LIST _nosp_src_names)
                message(FATAL_ERROR
                    "NOSP link-dependency-guard: target '${_nosp_tgt}' compiles "
                    "${_nosp_trigger} but not ${_nosp_req}. A translation unit that "
                    "calls out-of-line into a module must be linked with that module "
                    "(MinGW links whole object files, so the call is an unresolved "
                    "reference even when unused). Add ${_nosp_req_path} to "
                    "${_nosp_tgt}, or drop the out-of-line call from "
                    "${_nosp_trigger_path}.")
            endif()
        endforeach()
    endforeach()
endforeach()

# =============================================================================
# First-party attachment sweep (plan_strict_warning_flags_enforcement)
# =============================================================================
# Every first-party target defined in this directory must consume the
# nosp_warnings policy: examples already link it inside nosp_add_example(),
# and this sweep attaches it to every remaining first-party executable and
# library after all targets (including the cmake/examples fragments) exist,
# so no future target can escape the warning budget by accident. Fetched
# subprojects (raylib, Google Benchmark, Tracy, GoogleTest) define their
# targets in their own directories and are never enumerated here, and
# INTERFACE/UTILITY/imported targets carry no first-party sources, so the
# sweep cannot leak the policy into third-party code.
get_property(_nosp_warn_sweep_targets DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}"
             PROPERTY BUILDSYSTEM_TARGETS)
foreach(_nosp_tgt IN LISTS _nosp_warn_sweep_targets)
    # Namespaced names are imported/alias targets; they never have sources.
    if(_nosp_tgt MATCHES "::")
        continue()
    endif()
    get_target_property(_nosp_tgt_type "${_nosp_tgt}" TYPE)
    if(_nosp_tgt_type MATCHES "^(EXECUTABLE|STATIC_LIBRARY|SHARED_LIBRARY|MODULE_LIBRARY|OBJECT_LIBRARY)$")
        target_link_libraries("${_nosp_tgt}" PRIVATE nosp_warnings)
    endif()
endforeach()

# =============================================================================
# Entry-point sweep (plan_cmake_glob_hygiene.md)
# =============================================================================
# Runs after every target (including cmake/examples fragments) exists: each
# first-party executable must own exactly one main(), each library none.
nosp_sweep_target_entry_points()

# example-pfa-counts-pinned-all: the framework selftest has no model test to
# hold a pinned P/F/A string, so its verify CTest pins the exact measured line
# (tools/measure_example_pfa.py, 2026-10-15) instead of a bare "VERIFY OK".
if(TEST verify_nosp_example_framework_selftest)
    set_tests_properties(verify_nosp_example_framework_selftest PROPERTIES PASS_REGULAR_EXPRESSION
        "VERIFY OK \\(28 steps, 140 checks: 140 pass, 0 red, 0 n/a, 2 level\\(s\\)\\)")
endif()
