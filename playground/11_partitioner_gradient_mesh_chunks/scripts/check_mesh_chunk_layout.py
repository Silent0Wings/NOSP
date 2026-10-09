#!/usr/bin/env python3
"""Run variant B's own test suite and report what it proved.

Variant B (`MeshChunkLayout`) is the part of `partitioner-gradient-mesh-chunks`
this idea owns. Its suite is `tests/spatial/test_mesh_chunk_layout.cpp`; the
target that builds it belongs in `CMakeLists.txt` under the canonical build,
which this idea does not own (see README "Wiring").

This stage therefore refuses to invent a result:

  1. If the registered CTest binary exists (`build/bin/nosp_mesh_chunk_layout_tests.exe`)
     it is run, and its check/failure counts are reported.
  2. Otherwise, if an isolated build of the same sources exists
     (`build-variants/idea11-mesh-chunks/test_mesh_chunk_layout.exe`), that is run
     and the report says plainly that it came from an isolated build.
  3. Otherwise the stage fails with the exact CMake fragment needed, instead of
     reporting a green run that never happened.

Exit 0 only when the suite itself exits 0 (the layout's tests decide, not this
wrapper). Anything else is a flow ERROR.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]

# Registered CTest target first, isolated verification build second.
CANDIDATES = (
    REPO / "build" / "bin" / "nosp_mesh_chunk_layout_tests.exe",
    REPO / "build" / "tests" / "nosp_mesh_chunk_layout_tests.exe",
    REPO / "build-variants" / "idea11-mesh-chunks" / "test_mesh_chunk_layout.exe",
)

CMAKE_FRAGMENT = """\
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
"""

CHECK_RE = re.compile(r"(\d+)\s+checks,\s+(\d+)\s+failures")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--report", type=Path, help="write the markdown report here")
    args = ap.parse_args()

    binary = next((c for c in CANDIDATES if c.is_file()), None)
    if binary is None:
        print("no binary for variant B's suite was found. Looked for:", file=sys.stderr)
        for c in CANDIDATES:
            print(f"  {c}", file=sys.stderr)
        print(
            "\nRegister the target in CMakeLists.txt (the canonical build/ owner "
            "holds that file) with:\n\n" + CMAKE_FRAGMENT,
            file=sys.stderr,
        )
        return 1

    proc = subprocess.run([str(binary)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    combined = (proc.stdout or "") + (proc.stderr or "")
    match = CHECK_RE.search(combined)
    checks = int(match.group(1)) if match else -1
    failures = int(match.group(2)) if match else -1

    origin = ("the canonical CTest build (build/tests)"
              if binary.parent.name in ("bin", "tests") else "an ISOLATED build (not CTest-registered)")
    lines = [
        "# variant B (MeshChunkLayout) test suite",
        "",
        f"- binary: `{binary}`",
        f"- origin: {origin}",
        f"- exit code: {proc.returncode}",
        f"- checks: {checks}",
        f"- failures: {failures}",
        "",
        "## Output",
        "",
        "```",
        combined.strip(),
        "```",
    ]
    text = "\n".join(lines) + "\n"
    print(text)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text, encoding="utf-8")

    if checks < 0:
        print("the suite produced no check summary; treating that as a failure", file=sys.stderr)
        return 1
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
